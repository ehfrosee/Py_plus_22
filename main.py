"""
Flask приложение для отображения данных из Owen Cloud
Использует SQLAlchemy ORM для работы с БД
HW24
"""
import datetime as dt
from datetime import datetime
import os
import time
from functools import lru_cache
from flask import Flask, render_template, request, jsonify, session, flash, redirect, url_for
from owencloud_api import api
from owencloud_db import OwenCloudDatabase, create_database, Device, Parameter, ParameterData
from sqlalchemy import func, and_, or_, desc, asc
import logging

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')

# Контактная информация для страницы контактов
CONTACT_INFO = {
    'company': 'ООО "Мониторинг Systems"',
    'address': 'г. Москва, ул. Ленина, д. 1, офис 101',
    'phone': '+7 (495) 123-45-67',
    'email': 'info@monitoring-systems.ru',
    'support_email': 'support@monitoring-systems.ru',
    'working_hours': 'Пн-Пт: 9:00 - 18:00',
    'social': {
        'telegram': '@monitoring_bot',
        'github': 'github.com/monitoring-systems'
    }
}

# Кэш для результатов поиска
SEARCH_CACHE = {}
CACHE_TTL = 300  # 5 минут


# Глобальная переменная для пути к БД
def get_db_path():
    """Получение пути к БД на основе логина"""
    if api and api.login:
        clean_login = ''.join(c for c in api.login if c.isalnum() or c in '._-')
        return f'owencloud_{clean_login}.db'
    return 'owencloud_data.db'


# Инициализация БД
db = None


@app.before_request
def before_request():
    """Проверка API и инициализация БД перед каждым запросом"""
    global db
    if not api or not api.token:
        logger.warning("API не инициализирован для запроса %s", request.path)

    # Инициализируем БД если нужно
    if db is None and api and api.token:
        try:
            db_path = get_db_path()
            db = OwenCloudDatabase(db_path)
            db.connect()
            # Создаем таблицы, если их нет
            db.create_tables()
            logger.info(f"Подключение к БД {db_path} установлено")
        except Exception as e:
            logger.error(f"Ошибка подключения к БД: {e}")


@app.teardown_appcontext
def teardown_db(exception):
    """Закрытие соединения с БД после запроса"""
    global db
    if db:
        db.disconnect()
        db = None


def safe_api_call(func, *args, **kwargs):
    """
    Безопасный вызов API с обработкой ошибок

    Args:
        func: функция API для вызова
        *args, **kwargs: аргументы функции

    Returns:
        tuple: (result, error_message)
    """
    try:
        result = func(*args, **kwargs)
        if result is None:
            return None, "API вернул None"
        return result, None
    except Exception as e:
        error_msg = str(e)
        logger.error(f"Ошибка API вызова {func.__name__}: {error_msg}")
        return None, error_msg


@app.route('/')
def index():
    """
    Главная страница - список приборов
    """
    page_title = "Главная - Мониторинг приборов Owen Cloud"

    if not api or not api.token:
        return render_template('error.html',
                               error_message="Не удалось аутентифицироваться в Owen Cloud. Проверьте файл .env",
                               page_title=page_title)

    try:
        # Получаем список устройств с обработкой ошибок
        devices, error = safe_api_call(api.get_devices)

        if error:
            logger.error(f"Ошибка получения устройств: {error}")
            return render_template('error.html',
                                   error_message=f"Ошибка подключения к Owen Cloud API: {error}. Попробуйте обновить страницу позже.",
                                   page_title=page_title)

        if not devices:
            logger.warning("API вернул пустой список устройств")
            return render_template('error.html',
                                   error_message="Нет доступных устройств в Owen Cloud. Проверьте подключение.",
                                   page_title=page_title)

        if not isinstance(devices, list):
            logger.error(f"API вернул не список, а {type(devices)}")
            return render_template('error.html',
                                   error_message="Неверный формат данных от API",
                                   page_title=page_title)

        device_list = []
        for device in devices:
            if isinstance(device, dict):
                device_info = {
                    'id': device.get('id'),
                    'name': device.get('name', 'Без имени'),
                    'identifier': device.get('identifier', ''),
                    'type': device.get('type', ''),
                    'status': device.get('status', '')
                }
                device_list.append(device_info)

        return render_template('index.html',
                               devices=device_list,
                               page_title=page_title,
                               current_year=dt.datetime.now().year)

    except Exception as e:
        logger.exception(f"Неожиданная ошибка получения данных: {str(e)}")
        return render_template('error.html',
                               error_message=f"Произошла ошибка при загрузке данных: {str(e)}",
                               page_title=page_title)


@app.route('/contacts')
def contacts():
    """Страница с контактами"""
    page_title = "Контакты - Мониторинг приборов Owen Cloud"
    return render_template('contacts.html',
                           contact_info=CONTACT_INFO,
                           page_title=page_title,
                           current_year=datetime.now().year)


@app.route('/search', methods=['GET', 'POST'])
def search():
    """Страница с формой поиска приборов и параметров"""
    page_title = "Поиск - Мониторинг приборов Owen Cloud"
    search_results = None
    search_query = ""
    search_type = "devices"
    from_cache = False
    execution_time = 0
    error_message = None

    if request.method == 'POST':
        search_query = request.form.get('query', '').strip()
        search_type = request.form.get('search_type', 'devices')

        if search_query:
            cache_key = f"{search_type}:{search_query}"
            start_time = time.time()

            if cache_key in SEARCH_CACHE:
                cache_time, cached_results = SEARCH_CACHE[cache_key]
                if time.time() - cache_time < CACHE_TTL:
                    search_results = cached_results
                    from_cache = True
                    logger.info(f"Результаты поиска получены из кэша для запроса '{search_query}'")

            if not from_cache:
                try:
                    if search_type == 'devices':
                        search_results = search_devices(search_query)
                    else:
                        search_results = search_parameters(search_query)

                    if search_results and search_results.get('total', 0) > 0:
                        SEARCH_CACHE[cache_key] = (time.time(), search_results)
                        logger.info(f"Результаты поиска сохранены в кэш для запроса '{search_query}'")
                    else:
                        logger.info(f"Нет результатов для запроса '{search_query}'")

                except Exception as e:
                    error_message = f"Ошибка при выполнении поиска: {str(e)}"
                    logger.exception(f"Ошибка поиска: {e}")
                    search_results = {'total': 0, 'devices': [], 'parameters': [], 'error': str(e)}

            execution_time = round((time.time() - start_time) * 1000, 2)

    return render_template('search.html',
                           page_title=page_title,
                           search_results=search_results,
                           search_query=search_query,
                           search_type=search_type,
                           from_cache=from_cache,
                           execution_time=execution_time,
                           error_message=error_message,
                           current_year=dt.datetime.now().year)


def search_devices(query):
    """Поиск устройств по названию или идентификатору"""
    if not api or not api.token:
        logger.error("API не инициализирован или отсутствует токен")
        return {'total': 0, 'devices': [], 'error': 'API не доступен'}

    try:
        logger.info(f"Поиск устройств по запросу: '{query}'")
        all_devices, error = safe_api_call(api.get_devices)

        if error or not all_devices:
            logger.warning(f"Не удалось получить список устройств: {error}")
            return {'total': 0, 'devices': [], 'error': 'Не удалось получить данные от API'}

        if not isinstance(all_devices, list):
            logger.error(f"API вернуло не список: {type(all_devices)}")
            return {'total': 0, 'devices': [], 'error': 'Неверный формат данных'}

        query_lower = query.lower()
        results = []

        for device in all_devices:
            if not isinstance(device, dict):
                continue

            name = device.get('name', '').lower() if device.get('name') else ''
            identifier = device.get('identifier', '').lower() if device.get('identifier') else ''
            device_type = device.get('type', '').lower() if device.get('type') else ''

            if (query_lower in name or
                    query_lower in identifier or
                    query_lower in device_type):

                match_type = 'название'
                if query_lower in name:
                    match_type = 'название'
                elif query_lower in identifier:
                    match_type = 'серийный номер'
                elif query_lower in device_type:
                    match_type = 'тип'

                results.append({
                    'id': device.get('id'),
                    'name': device.get('name', 'Без имени'),
                    'identifier': device.get('identifier', ''),
                    'type': device.get('type', ''),
                    'status': device.get('status', 'offline'),
                    'match_type': match_type
                })

        logger.info(f"Найдено {len(results)} устройств по запросу '{query}'")
        return {'total': len(results), 'devices': results}

    except Exception as e:
        logger.exception(f"Ошибка при поиске устройств: {e}")
        return {'total': 0, 'devices': [], 'error': str(e)}


def search_parameters(query):
    """Поиск параметров по названию или описанию"""
    if not api or not api.token:
        logger.error("API не инициализирован или отсутствует токен")
        return {'total': 0, 'parameters': [], 'error': 'API не доступен'}

    try:
        logger.info(f"Поиск параметров по запросу: '{query}'")
        all_devices, error = safe_api_call(api.get_devices)

        if error or not all_devices:
            logger.warning(f"Не удалось получить список устройств: {error}")
            return {'total': 0, 'parameters': [], 'error': 'Не удалось получить данные от API'}

        if not isinstance(all_devices, list):
            logger.error(f"API вернуло не список: {type(all_devices)}")
            return {'total': 0, 'parameters': [], 'error': 'Неверный формат данных'}

        query_lower = query.lower()
        results = []

        for device in all_devices:
            if not isinstance(device, dict):
                continue

            device_id = device.get('id')
            device_name = device.get('name', 'Без имени')

            if not device_id:
                continue

            try:
                device_info, dev_error = safe_api_call(api.get_device_info, device_id)
                if dev_error or not device_info:
                    logger.warning(f"Не удалось получить информацию об устройстве {device_id}: {dev_error}")
                    continue

                if 'parameters' not in device_info:
                    continue

                parameters = device_info.get('parameters', [])
                if not isinstance(parameters, list):
                    continue

                for param in parameters:
                    if not isinstance(param, dict):
                        continue

                    param_name = param.get('name', '').lower() if param.get('name') else ''
                    param_desc = param.get('description', '').lower() if param.get('description') else ''
                    param_code = param.get('code', '').lower() if param.get('code') else ''

                    if (query_lower in param_name or
                            query_lower in param_desc or
                            query_lower in param_code):

                        match_type = 'название'
                        if query_lower in param_name:
                            match_type = 'название'
                        elif query_lower in param_desc:
                            match_type = 'описание'
                        elif query_lower in param_code:
                            match_type = 'код'

                        results.append({
                            'id': param.get('id'),
                            'name': param.get('name', 'Без имени'),
                            'description': param.get('description', ''),
                            'device_id': device_id,
                            'device_name': device_name,
                            'unit': param.get('unit', ''),
                            'in_graphs': param.get('in_graphs', 0),
                            'match_type': match_type
                        })

            except Exception as e:
                logger.error(f"Ошибка обработки устройства {device_id}: {e}")
                continue

        logger.info(f"Найдено {len(results)} параметров по запросу '{query}'")
        return {'total': len(results), 'parameters': results}

    except Exception as e:
        logger.exception(f"Ошибка при поиске параметров: {e}")
        return {'total': 0, 'parameters': [], 'error': str(e)}


@app.route('/clear-cache')
def clear_cache():
    """Очистка кэша поиска"""
    global SEARCH_CACHE
    SEARCH_CACHE.clear()
    flash('Кэш поиска успешно очищен', 'success')
    return redirect(url_for('search'))


@app.route('/device/<int:device_id>')
def device_detail(device_id):
    """Страница детальной информации о приборе"""
    if not api or not api.token:
        return render_template('error.html',
                               error_message="Не удалось аутентифицироваться в Owen Cloud. Проверьте файл .env")

    try:
        device_info, error = safe_api_call(api.get_device_info, device_id)

        if error or not device_info:
            return render_template('error.html',
                                   error_message=f"Не удалось получить информацию об устройстве {device_id}: {error or 'устройство не найдено'}")

        last_dates, ld_error = safe_api_call(api.get_device_lastdates, device_id)

        parameters_data = {}
        if device_info and 'parameters' in device_info:
            param_ids = []
            for param in device_info['parameters']:
                if 'id' in param:
                    param_ids.append(param['id'])

            if param_ids:
                last_data, data_error = safe_api_call(api.get_parameters_lastdata, param_ids)
                if last_data and 'data' in last_data:
                    for param_data in last_data['data']:
                        param_id = param_data.get('id')
                        parameters_data[param_id] = {
                            'value': param_data.get('value'),
                            'time': param_data.get('time'),
                            'status': param_data.get('status')
                        }

        return render_template('device_detail.html',
                               device=device_info,
                               last_dates=last_dates,
                               parameters_data=device_info.get('parameters', []))

    except Exception as e:
        logger.exception(f"Ошибка получения данных устройства: {e}")
        return render_template('error.html',
                               error_message=f"Ошибка получения данных прибора: {str(e)}")


@app.route('/api/device/<int:device_id>/parameters')
def device_parameters_api(device_id):
    """API endpoint для получения данных параметров устройства"""
    if not api or not api.token:
        return jsonify({'error': 'Не удалось аутентифицироваться'}), 401

    try:
        device_info, error = safe_api_call(api.get_device_info, device_id)

        if error or not device_info:
            return jsonify({'error': f'Устройство не найдено: {error}'}), 404

        parameters = device_info.get('parameters', [])
        formatted_params = []
        for param in parameters:
            param_data = {
                'id': param.get('id'),
                'name': param.get('name', ''),
                'description': param.get('description', ''),
                'address': param.get('address', ''),
                'type': param.get('type', ''),
                'unit': param.get('unit', ''),
                'access': param.get('access', '')
            }
            formatted_params.append(param_data)

        return jsonify({
            'device_id': device_id,
            'device_name': device_info.get('name', ''),
            'parameters': formatted_params
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/device/<int:device_id>/archive/batch')
def device_archive_batch_api(device_id):
    """API endpoint для получения архивных данных устройства одним запросом"""
    if not api or not api.token:
        return jsonify({'error': 'Не удалось аутентифицироваться'}), 401

    try:
        start = request.args.get('start')
        end = request.args.get('end')
        step = request.args.get('step', 1, type=int)

        if not start or not end:
            return jsonify({'error': 'Не указаны даты начала и конца'}), 400

        device_info, error = safe_api_call(api.get_device_info, device_id)

        if error or not device_info:
            return jsonify({'error': f'Устройство не найдено: {error}'}), 404

        if 'parameters' not in device_info:
            return jsonify({'error': 'Нет параметров у устройства'}), 404

        parameters = device_info.get('parameters', [])
        graph_parameters = [p for p in parameters if p.get('in_graphs') == 1]

        if not graph_parameters:
            return jsonify({'error': 'Нет параметров для отображения на графиках'}), 404

        param_ids = [p['id'] for p in graph_parameters]
        param_names = {p['id']: p['name'] for p in graph_parameters}

        raw_data, data_error = safe_api_call(api.get_parameters_data_batch, param_ids, start, end, step, batch_size=10)

        if data_error or not raw_data:
            return jsonify({'error': f'Ошибка получения данных: {data_error}', 'data': []}), 500

        if 'data' not in raw_data:
            return jsonify({'message': 'Нет данных за указанный период', 'data': []})

        formatted_data = []
        for param_item in raw_data['data']:
            param_id = param_item.get('id')
            param_name = param_names.get(param_id, f'param_{param_id}')

            values = param_item.get('values', [])
            if values:
                for val in values:
                    formatted_data.append({
                        'parameter_id': param_id,
                        'parameter_name': param_name,
                        'timestamp': val.get('d'),
                        'value': val.get('v'),
                        'formatted_time': datetime.fromtimestamp(val.get('d')).strftime('%Y-%m-%d %H:%M:%S') if val.get('d') else None
                    })

        return jsonify({
            'device_id': device_id,
            'device_name': device_info.get('name', ''),
            'start': start,
            'end': end,
            'parameters_count': len(graph_parameters),
            'data_points': len(formatted_data),
            'data': formatted_data
        })

    except Exception as e:
        logger.exception(f"Ошибка в API batch: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/parameter/<int:param_id>/history')
def parameter_history_api(param_id):
    """API endpoint для получения исторических данных параметра"""
    if not api or not api.token:
        return jsonify({'error': 'Не удалось аутентифицироваться'}), 401

    try:
        start = request.args.get('start')
        end = request.args.get('end')
        step = request.args.get('step', 1, type=int)

        if not start or not end:
            return jsonify({'error': 'Не указаны даты начала и конца'}), 400

        history_data, error = safe_api_call(api.get_parameters_data, [param_id], start, end, step)

        if error or not history_data:
            return jsonify({'error': f'Данные не получены: {error}'}), 404

        return jsonify(history_data)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.template_filter('datetime')
def format_datetime(timestamp, dt_format='%d.%m.%Y %H:%M:%S'):
    if timestamp:
        return datetime.fromtimestamp(int(timestamp)).strftime(dt_format)
    return ''


@app.route('/device/<int:device_id>/table')
def device_detail_table(device_id):
    """Страница таблицы архивных данных прибора"""
    if not api or not api.token:
        return render_template('error.html',
                               error_message="Не удалось аутентифицироваться в Owen Cloud. Проверьте файл .env")
    try:
        device_info, error = safe_api_call(api.get_device_info, device_id)
        if error or not device_info:
            return render_template('error.html',
                                   error_message=f"Не удалось получить информацию об устройстве {device_id}: {error}")
        return render_template('detail_table.html', device=device_info)
    except Exception as e:
        logger.exception(f"Ошибка получения данных устройства: {e}")
        return render_template('error.html',
                               error_message=f"Ошибка получения данных прибора: {str(e)}")


@app.route('/device/<int:device_id>/archive')
def device_archive(device_id):
    """Страница архивных данных прибора"""
    if not api or not api.token:
        return render_template('error.html',
                               error_message="Не удалось аутентифицироваться в Owen Cloud. Проверьте файл .env")

    try:
        device_info, error = safe_api_call(api.get_device_info, device_id)

        if error or not device_info:
            return render_template('error.html',
                                   error_message=f"Не удалось получить информацию об устройстве {device_id}: {error}")

        start = request.args.get('start')
        end = request.args.get('end')
        step = request.args.get('step', 60, type=int)
        save_to_db = request.args.get('save_to_db') == '1'

        archive_data = None
        error_message = None
        save_result = None

        now = dt.datetime.now()
        end_dt = now
        start_dt = end_dt - dt.timedelta(days=1)

        default_start = start_dt.strftime('%Y-%m-%dT%H:%M')
        default_end = end_dt.strftime('%Y-%m-%dT%H:%M')

        start = start if start else default_start
        end = end if end else default_end

        # Сохранение в БД через ORM
        if save_to_db and db and db.session:
            try:
                start_api = start.replace('T', ' ') + ':00' if 'T' in start else start
                end_api = end.replace('T', ' ') + ':00' if 'T' in end else end

                flash(f'Сохранение данных в БД за период {start_api} - {end_api}...', 'info')

                stats = db.add_device_archive_data(device_id, api, start_api, end_api, step)

                save_result = {
                    'success': True,
                    'records': stats.get('total_records', 0),
                    'parameters': stats.get('parameters_with_data', 0)
                }

                flash(f'Сохранено {save_result["records"]} записей для {save_result["parameters"]} параметров', 'success')

            except Exception as e:
                error_message = f"Ошибка сохранения в БД: {str(e)}"
                flash(error_message, 'error')
                logger.error(f"Ошибка сохранения в БД: {e}")

        # Загрузка данных для отображения
        if start and end:
            parameters = device_info.get('parameters', [])
            graph_parameters = [p for p in parameters if p.get('in_graphs') == 1]

            if graph_parameters:
                param_ids = [p['id'] for p in graph_parameters]
                param_names = {p['id']: p['name'] for p in graph_parameters}

                start_api = start.replace('T', ' ') + ':00' if 'T' in start else start
                end_api = end.replace('T', ' ') + ':00' if 'T' in end else end

                raw_data, data_error = safe_api_call(api.get_parameters_data_batch, param_ids, start_api, end_api, step, batch_size=5)

                if data_error:
                    error_message = f"Ошибка получения данных: {data_error}"
                elif raw_data and 'data' in raw_data and raw_data['data']:
                    archive_data = prepare_archive_table_data(raw_data, param_names)
                else:
                    error_message = "Нет данных за указанный период"
            else:
                error_message = "Нет параметров для отображения на графиках"

        return render_template('detail_table.html',
                               device=device_info,
                               start=start,
                               end=end,
                               step=step,
                               archive_data=archive_data,
                               error_message=error_message,
                               save_result=save_result,
                               current_year=dt.datetime.now().year)

    except Exception as e:
        logger.exception(f"Ошибка получения архивных данных: {e}")
        return render_template('error.html',
                               error_message=f"Ошибка получения архивных данных: {str(e)}")


def prepare_archive_table_data(raw_data, param_names):
    """Подготовка данных для таблицы архивных данных"""
    if not raw_data or 'data' not in raw_data:
        return None

    time_groups = {}

    for param_item in raw_data['data']:
        param_id = param_item.get('id')
        param_name = param_names.get(param_id, f'param_{param_id}')

        values = param_item.get('values', [])
        for val in values:
            timestamp = val.get('d')
            value = val.get('v')

            if timestamp:
                try:
                    dt_obj = datetime.fromtimestamp(timestamp)

                    if timestamp not in time_groups:
                        time_groups[timestamp] = {
                            'datetime': dt_obj,
                            'params': {}
                        }

                    time_groups[timestamp]['params'][param_name] = value

                except Exception as e:
                    print(f"Ошибка обработки timestamp {timestamp}: {e}")
                    continue

    if not time_groups:
        return None

    sorted_time_groups = dict(sorted(time_groups.items()))
    all_param_names = sorted(list(param_names.values()))

    return {
        'time_groups': sorted_time_groups,
        'param_names': all_param_names,
        'total_records': len(sorted_time_groups)
    }


@app.route('/debug/api-status')
def debug_api_status():
    """Маршрут для отладки состояния API"""
    status = {
        'api_initialized': api is not None,
        'has_token': api.token is not None if api else False,
        'login_configured': api.login is not None if api else False,
        'token_valid': False,
        'devices_fetched': False,
        'devices_count': 0,
        'error': None
    }

    if api and api.token:
        try:
            devices, error = safe_api_call(api.get_devices)
            if error:
                status['error'] = error
            else:
                status['devices_fetched'] = devices is not None
                status['devices_count'] = len(devices) if devices else 0
                status['token_valid'] = True
        except Exception as e:
            status['error'] = str(e)

    return jsonify(status)


# ============= МАРШРУТЫ ДЛЯ АДМИНИСТРИРОВАНИЯ БД =============

@app.route('/admin/db')
def admin_db():
    """Страница администрирования базы данных"""
    page_title = "Администрирование БД - Мониторинг приборов Owen Cloud"

    db_info = {
        'db_name': os.path.basename(get_db_path()) if api else 'Не определена',
        'db_path': get_db_path() if api else 'Не определена',
        'exists': False,
        'size_mb': 0,
        'modified': '—',
        'stats': None
    }

    devices_in_db = []

    if db and db.session:
        db_path = db.db_path
        if os.path.exists(db_path):
            db_info['exists'] = True
            db_info['size_mb'] = round(os.path.getsize(db_path) / (1024 * 1024), 2)
            db_info['modified'] = dt.datetime.fromtimestamp(
                os.path.getmtime(db_path)
            ).strftime('%d.%m.%Y %H:%M:%S')

            try:
                # Используем ORM для получения статистики
                devices_count = db.session.query(Device).count()
                params_count = db.session.query(Parameter).count()
                graph_params_count = db.session.query(Parameter).filter(Parameter.in_graphs == True).count()
                archive_count = db.session.query(ParameterData).count()

                db_info['stats'] = {
                    'devices': devices_count,
                    'parameters': params_count,
                    'graph_parameters': graph_params_count,
                    'archive_records': archive_count
                }

                # Получаем список устройств со статистикой через ORM
                devices_stats = db.session.query(
                    Device,
                    func.count(Parameter.id).label('param_count')
                ).outerjoin(Parameter, Device.id == Parameter.device_id)\
                 .group_by(Device.id).all()

                devices_in_db = []
                for device, param_count in devices_stats:
                    devices_in_db.append({
                        'id': device.id,
                        'name': device.name,
                        'identifier': device.identifier,
                        'type': device.type,
                        'status': device.status,
                        'parameters_count': param_count or 0
                    })

            except Exception as e:
                logger.error(f"Ошибка получения статистики БД: {e}")

    return render_template('admin_db.html',
                           page_title=page_title,
                           db_info=db_info,
                           devices_in_db=devices_in_db,
                           current_year=dt.datetime.now().year)


@app.route('/admin/db/create', methods=['POST'])
def admin_db_create():
    """Создание новой базы данных"""
    global db

    try:
        db_path = get_db_path()

        if db:
            db.disconnect()
            db = None

        db = OwenCloudDatabase(db_path)
        db.connect()
        db.create_tables()

        flash(f'База данных {os.path.basename(db_path)} успешно создана', 'success')
        logger.info(f"База данных {db_path} создана")

    except Exception as e:
        flash(f'Ошибка создания БД: {str(e)}', 'error')
        logger.error(f"Ошибка создания БД: {e}")

    return redirect(url_for('admin_db'))


@app.route('/admin/db/delete', methods=['POST'])
def admin_db_delete():
    """Удаление файла базы данных"""
    global db

    try:
        db_path = get_db_path()

        if db:
            db.disconnect()
            db = None

        if os.path.exists(db_path):
            os.remove(db_path)
            flash(f'База данных {os.path.basename(db_path)} удалена', 'success')
            logger.info(f"База данных {db_path} удалена")
        else:
            flash('База данных не существует', 'info')

    except Exception as e:
        flash(f'Ошибка удаления БД: {str(e)}', 'error')
        logger.error(f"Ошибка удаления БД: {e}")

    return redirect(url_for('admin_db'))


@app.route('/admin/db/update-devices', methods=['POST'])
def admin_db_update_devices():
    """Обновление списка устройств в БД через ORM"""
    if not db or not db.session:
        flash('База данных не инициализирована', 'error')
        return redirect(url_for('admin_db'))

    if not api or not api.token:
        flash('API не доступен', 'error')
        return redirect(url_for('admin_db'))

    try:
        devices, error = safe_api_call(api.get_devices)

        if error or not devices:
            flash(f'Не удалось получить список устройств: {error}', 'error')
            return redirect(url_for('admin_db'))

        added = 0
        updated = 0
        params_added = 0

        for device in devices:
            if not isinstance(device, dict):
                continue

            try:
                # Проверяем существование устройства через ORM
                existing_device = db.session.query(Device).filter(Device.id == device.get('id')).first()

                if existing_device:
                    existing_device.name = device.get('name', '')
                    existing_device.identifier = device.get('identifier', '')
                    existing_device.type = device.get('type', '')
                    existing_device.status = device.get('status', '')
                    existing_device.updated_at = datetime.now()
                    updated += 1
                else:
                    new_device = Device(
                        id=device.get('id'),
                        name=device.get('name', ''),
                        identifier=device.get('identifier', ''),
                        type=device.get('type', ''),
                        status=device.get('status', '')
                    )
                    db.session.add(new_device)
                    added += 1

                db.session.flush()

                # Добавляем параметры устройства
                device_info, dev_error = safe_api_call(api.get_device_info, device.get('id'))
                if dev_error:
                    logger.warning(f"Не удалось получить параметры устройства {device.get('id')}: {dev_error}")
                    continue

                if device_info and 'parameters' in device_info:
                    for param in device_info['parameters']:
                        if not isinstance(param, dict):
                            continue

                        existing_param = db.session.query(Parameter).filter(
                            Parameter.id == param.get('id')
                        ).first()

                        if not existing_param:
                            new_param = Parameter(
                                id=param.get('id'),
                                device_id=device.get('id'),
                                name=param.get('name', ''),
                                description=param.get('description', ''),
                                code=param.get('code', ''),
                                unit=param.get('unit', ''),
                                type=param.get('type', ''),
                                address=param.get('address', ''),
                                access=param.get('access', ''),
                                in_graphs=param.get('in_graphs', 0)
                            )
                            db.session.add(new_param)
                            params_added += 1

            except Exception as e:
                logger.error(f"Ошибка обработки устройства {device.get('id')}: {e}")
                continue

        db.session.commit()
        flash(f'Устройства обновлены: добавлено {added}, обновлено {updated}, параметров добавлено {params_added}', 'success')

    except Exception as e:
        flash(f'Ошибка обновления устройств: {str(e)}', 'error')
        db.session.rollback()
        logger.error(f"Ошибка обновления устройств: {e}")

    return redirect(url_for('admin_db'))


@app.route('/admin/db/update-all', methods=['POST'])
def admin_db_update_all():
    """Обновление всех данных для всех устройств"""
    if not db or not db.session:
        flash('База данных не инициализирована', 'error')
        return redirect(url_for('admin_db'))

    if not api or not api.token:
        flash('API не доступен', 'error')
        return redirect(url_for('admin_db'))

    try:
        days_back = int(request.form.get('days_back', 1))
        step = int(request.form.get('step', 60))

        end_date = datetime.now()
        start_date = end_date - dt.timedelta(days=days_back)

        start_str = start_date.strftime('%Y-%m-%d %H:%M:%S')
        end_str = end_date.strftime('%Y-%m-%d %H:%M:%S')

        flash(f'Начато обновление данных за {days_back} дн. с шагом {step} сек...', 'info')

        stats = db.add_all_devices_archive_data(api, start_str, end_str, step)

        total_records = sum(s.get('total_records', 0) for s in stats)
        devices_with_data = sum(1 for s in stats if s.get('total_records', 0) > 0)

        flash(f'Обновление завершено: {len(stats)} устройств обработано, '
              f'{devices_with_data} с данными, всего {total_records} записей', 'success')

    except Exception as e:
        flash(f'Ошибка обновления данных: {str(e)}', 'error')
        logger.error(f"Ошибка обновления всех данных: {e}")

    return redirect(url_for('admin_db'))


@app.route('/admin/db/delete-device/<int:device_id>', methods=['POST'])
def admin_db_delete_device(device_id):
    """Удаление устройства из БД через ORM"""
    if not db or not db.session:
        flash('База данных не инициализирована', 'error')
        return redirect(url_for('admin_db'))

    try:
        if db.delete_device_data(device_id):
            flash(f'Устройство {device_id} и все его данные удалены', 'success')
        else:
            flash(f'Ошибка удаления устройства {device_id}', 'error')
    except Exception as e:
        flash(f'Ошибка: {str(e)}', 'error')
        db.session.rollback()

    return redirect(url_for('admin_db'))


@app.route('/admin/db/export')
def admin_db_export():
    """Экспорт данных в JSON через ORM"""
    if not db or not db.session:
        flash('База данных не инициализирована', 'error')
        return redirect(url_for('admin_db'))

    try:
        filename = f'export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'

        if db.export_to_json(output_file=filename):
            flash(f'Данные экспортированы в {filename}', 'success')
        else:
            flash('Ошибка экспорта данных', 'error')
    except Exception as e:
        flash(f'Ошибка: {str(e)}', 'error')

    return redirect(url_for('admin_db'))


@app.route('/admin/db/stats')
def admin_db_stats():
    """Детальная статистика по БД через ORM"""
    if not db or not db.session:
        return jsonify({'error': 'База данных не инициализирована'}), 500

    try:
        stats = {}

        # Статистика по устройствам
        total_devices = db.session.query(Device).count()
        online_devices = db.session.query(Device).filter(Device.status == 'online').count()
        offline_devices = total_devices - online_devices

        stats['devices'] = {
            'total': total_devices,
            'online': online_devices,
            'offline': offline_devices
        }

        # Статистика по параметрам
        total_params = db.session.query(Parameter).count()
        graph_params = db.session.query(Parameter).filter(Parameter.in_graphs == True).count()

        stats['parameters'] = {
            'total': total_params,
            'for_graphs': graph_params
        }

        # Статистика по архивам
        total_records = db.session.query(ParameterData).count()
        devices_with_data = db.session.query(ParameterData.device_id).distinct().count()
        params_with_data = db.session.query(ParameterData.parameter_id).distinct().count()

        oldest_data = db.session.query(func.min(ParameterData.timestamp)).scalar()
        newest_data = db.session.query(func.max(ParameterData.timestamp)).scalar()

        archive_stats = {
            'total_records': total_records,
            'devices_with_data': devices_with_data,
            'parameters_with_data': params_with_data,
            'oldest_data': dt.datetime.fromtimestamp(oldest_data).strftime('%d.%m.%Y %H:%M:%S') if oldest_data else None,
            'newest_data': dt.datetime.fromtimestamp(newest_data).strftime('%d.%m.%Y %H:%M:%S') if newest_data else None
        }
        stats['archive'] = archive_stats

        # Топ устройств по количеству данных
        top_devices = db.session.query(
            Device.id, Device.name,
            func.count(ParameterData.id).label('records_count'),
            func.min(ParameterData.timestamp).label('first_record'),
            func.max(ParameterData.timestamp).label('last_record')
        ).join(ParameterData, Device.id == ParameterData.device_id, isouter=True)\
         .group_by(Device.id)\
         .order_by(desc('records_count'))\
         .limit(10).all()

        stats['top_devices'] = [
            {
                'id': d[0],
                'name': d[1],
                'records_count': d[2] or 0,
                'first_record': d[3],
                'last_record': d[4]
            }
            for d in top_devices
        ]

        return jsonify(stats)

    except Exception as e:
        logger.error(f"Ошибка получения статистики: {e}")
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    from dotenv import load_dotenv
    load_dotenv()

    debug_mode = os.getenv('DEBUG', 'False').lower() in ('true', '1', 't')
    port = int(os.getenv('PORT', 5000))

    if not api or not api.token:
        print("=" * 60)
        print("ВНИМАНИЕ: API не инициализирован корректно!")
        print("Создайте файл .env с переменными:")
        print("OWEN_CLOUD_LOGIN=ваш_логин")
        print("OWEN_CLOUD_PASSWORD=ваш_пароль")
        print("=" * 60)
    else:
        print("=" * 60)
        print("API успешно инициализирован")
        print(f"Логин: {api.login}")
        print(f"Токен получен: {bool(api.token)}")
        print("=" * 60)

    app.run(debug=debug_mode, port=port)