"""
Flask приложение для отображения данных из Owen Cloud
"""
import datetime as dt
from datetime import datetime
import os
import time
from functools import lru_cache
from flask import Flask, render_template, request, jsonify, session, flash, redirect, url_for
from owencloud_api import api
from owencloud_db import OwenCloudDatabase, create_database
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

# Кэш для результатов поиска (простое решение для демонстрации)
SEARCH_CACHE = {}
CACHE_TTL = 300  # 5 минут


# Глобальная переменная для пути к БД
def get_db_path():
    """Получение пути к БД на основе логина"""
    if api and api.login:
        # Очищаем логин от недопустимых символов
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
        # Получаем список устройств
        devices = api.get_devices()
        # Форматируем данные для отображения
        device_list = []
        for device in devices:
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
        logger.exception(f"Ошибка получения данных: {str(e)}")
        return render_template('error.html',
                               error_message=f"Ошибка получения данных: {str(e)}",
                               page_title=page_title)


@app.route('/contacts')
def contacts():
    """
    Страница с контактами
    """
    page_title = "Контакты - Мониторинг приборов Owen Cloud"

    return render_template('contacts.html',
                           contact_info=CONTACT_INFO,
                           page_title=page_title,
                           current_year=datetime.datetime.now().year)


@app.route('/search', methods=['GET', 'POST'])
def search():
    """
    Страница с формой поиска приборов и параметров
    """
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

    # Важно: передаем правильные переменные в шаблон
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
    """
    Поиск устройств по названию или идентификатору
    """
    if not api or not api.token:
        logger.error("API не инициализирован или отсутствует токен")
        return {'total': 0, 'items': [], 'error': 'API не доступен'}

    try:
        logger.info(f"Поиск устройств по запросу: '{query}'")
        all_devices = api.get_devices()

        if not all_devices:
            logger.warning("Не удалось получить список устройств от API")
            return {'total': 0, 'items': []}

        if not isinstance(all_devices, list):
            logger.error(f"API вернуло не список: {type(all_devices)}")
            return {'total': 0, 'items': []}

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
        return {
            'total': len(results),
            'items': results
        }

    except Exception as e:
        logger.exception(f"Ошибка при поиске устройств: {e}")
        return {'total': 0, 'items': [], 'error': str(e)}


def search_parameters(query):
    """
    Поиск параметров по названию или описанию
    """
    if not api or not api.token:
        logger.error("API не инициализирован или отсутствует токен")
        return {'total': 0, 'items': [], 'error': 'API не доступен'}

    try:
        logger.info(f"Поиск параметров по запросу: '{query}'")
        all_devices = api.get_devices()

        if not all_devices or not isinstance(all_devices, list):
            logger.warning("Не удалось получить список устройств от API")
            return {'total': 0, 'items': []}

        query_lower = query.lower()
        results = []

        for device in all_devices:
            if not isinstance(device, dict):
                continue

            device_id = device.get('id')
            device_name = device.get('name', 'Без имени')

            if not device_id:
                continue

            # Получаем информацию об устройстве с параметрами
            try:
                device_info = api.get_device_info(device_id)
            except Exception as e:
                logger.error(f"Ошибка получения информации об устройстве {device_id}: {e}")
                continue

            if not device_info or 'parameters' not in device_info:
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

        logger.info(f"Найдено {len(results)} параметров по запросу '{query}'")
        return {
            'total': len(results),
            'items': results
        }

    except Exception as e:
        logger.exception(f"Ошибка при поиске параметров: {e}")
        return {'total': 0, 'items': [], 'error': str(e)}


@app.route('/results')
def results():
    """
    Страница с результатами (альтернативный вариант отображения результатов поиска)
    """
    page_title = "Результаты поиска - Мониторинг приборов Owen Cloud"

    # Получаем параметры из URL
    device_id = request.args.get('device_id', type=int)
    param_id = request.args.get('param_id', type=int)

    result_data = None
    result_type = None

    if device_id:
        # Показываем детали устройства
        result_type = 'device'
        try:
            device_info = api.get_device_info(device_id)
            if device_info:
                result_data = {
                    'id': device_info.get('id'),
                    'name': device_info.get('name'),
                    'identifier': device_info.get('identifier'),
                    'model': device_info.get('model'),
                    'parameters_count': len(device_info.get('parameters', []))
                }
        except Exception as e:
            logger.error(f"Ошибка получения устройства {device_id}: {e}")

    return render_template('results.html',
                           page_title=page_title,
                           result_type=result_type,
                           result_data=result_data,
                           current_year=datetime.datetime.now().year)


def search_devices(query):
    """
    Поиск устройств по названию или идентификатору
    """
    if not api or not api.token:
        logger.error("API не инициализирован или отсутствует токен")
        return {'total': 0, 'devices': [], 'error': 'API не доступен'}  # Изменено items -> devices

    try:
        logger.info(f"Поиск устройств по запросу: '{query}'")
        all_devices = api.get_devices()

        if not all_devices:
            logger.warning("Не удалось получить список устройств от API")
            return {'total': 0, 'devices': []}  # Изменено items -> devices

        if not isinstance(all_devices, list):
            logger.error(f"API вернуло не список: {type(all_devices)}")
            return {'total': 0, 'devices': []}  # Изменено items -> devices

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
        return {
            'total': len(results),
            'devices': results  # Изменено items -> devices
        }

    except Exception as e:
        logger.exception(f"Ошибка при поиске устройств: {e}")
        return {'total': 0, 'devices': [], 'error': str(e)}  # Изменено items -> devices


def search_parameters(query):
    """
    Поиск параметров по названию или описанию
    """
    if not api or not api.token:
        logger.error("API не инициализирован или отсутствует токен")
        return {'total': 0, 'parameters': [], 'error': 'API не доступен'}  # Изменено items -> parameters

    try:
        logger.info(f"Поиск параметров по запросу: '{query}'")
        all_devices = api.get_devices()

        if not all_devices or not isinstance(all_devices, list):
            logger.warning("Не удалось получить список устройств от API")
            return {'total': 0, 'parameters': []}  # Изменено items -> parameters

        query_lower = query.lower()
        results = []

        for device in all_devices:
            if not isinstance(device, dict):
                continue

            device_id = device.get('id')
            device_name = device.get('name', 'Без имени')

            if not device_id:
                continue

            # Получаем информацию об устройстве с параметрами
            try:
                device_info = api.get_device_info(device_id)
            except Exception as e:
                logger.error(f"Ошибка получения информации об устройстве {device_id}: {e}")
                continue

            if not device_info or 'parameters' not in device_info:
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

        logger.info(f"Найдено {len(results)} параметров по запросу '{query}'")
        return {
            'total': len(results),
            'parameters': results  # Изменено items -> parameters
        }

    except Exception as e:
        logger.exception(f"Ошибка при поиске параметров: {e}")
        return {'total': 0, 'parameters': [], 'error': str(e)}  # Изменено items -> parameters


@app.route('/clear-cache')
def clear_cache():
    """
    Очистка кэша поиска (доступно только администраторам)
    В реальном проекте здесь должна быть проверка прав
    """
    global SEARCH_CACHE
    SEARCH_CACHE.clear()
    flash('Кэш поиска успешно очищен', 'success')
    return redirect(url_for('search'))


@app.route('/device/<int:device_id>')
def device_detail(device_id):
    """
    Страница детальной информации о приборе
    """
    if not api or not api.token:
        return render_template('error.html',
                               error_message="Не удалось аутентифицироваться в Owen Cloud. Проверьте файл .env")

    try:
        # Получаем информацию об устройстве
        device_info = api.get_device_info(device_id)
        # Получаем последние даты данных
        last_dates = api.get_device_lastdates(device_id)
        # Если есть параметры, получаем последние данные
        parameters_data = {}
        if device_info and 'parameters' in device_info:
            # Собираем ID параметров
            param_ids = []
            for param in device_info['parameters']:
                if 'id' in param:
                    param_ids.append(param['id'])

            # Получаем последние данные параметров
            if param_ids:
                last_data = api.get_parameters_lastdata(param_ids)
                if last_data and 'data' in last_data:
                    for param_data in last_data['data']:
                        param_id = param_data['id']
                        parameters_data[param_id] = {
                            'value': param_data.get('value'),
                            'time': param_data.get('time'),
                            'status': param_data.get('status')
                        }

        return render_template('device_detail.html',
                               device=device_info,
                               last_dates=last_dates,
                               parameters_data=device_info['parameters'])

    except Exception as e:
        return render_template('error.html',
                               error_message=f"Ошибка получения данных прибора: {str(e)}")


@app.route('/api/device/<int:device_id>/parameters')
def device_parameters_api(device_id):
    """
    API endpoint для получения данных параметров устройства
    """
    if not api or not api.token:
        return jsonify({'error': 'Не удалось аутентифицироваться'}), 401

    try:
        device_info = api.get_device_info(device_id)

        if not device_info:
            return jsonify({'error': 'Устройство не найдено'}), 404

        # Получаем параметры устройства
        parameters = device_info.get('parameters', [])

        # Форматируем данные параметров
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


# Добавьте новый endpoint для массового получения данных
@app.route('/api/device/<int:device_id>/archive/batch')
def device_archive_batch_api(device_id):
    """
    API endpoint для получения архивных данных устройства одним запросом
    """
    if not api or not api.token:
        return jsonify({'error': 'Не удалось аутентифицироваться'}), 401

    try:
        # Получаем параметры из запроса
        start = request.args.get('start')
        end = request.args.get('end')
        step = request.args.get('step', 1, type=int)

        if not start or not end:
            return jsonify({'error': 'Не указаны даты начала и конца'}), 400

        # Получаем информацию об устройстве и его параметрах
        device_info = api.get_device_info(device_id)
        if not device_info or 'parameters' not in device_info:
            return jsonify({'error': 'Устройство не найдено или нет параметров'}), 404

        # Фильтруем параметры с in_graphs=1
        parameters = device_info.get('parameters', [])
        graph_parameters = [p for p in parameters if p.get('in_graphs') == 1]

        if not graph_parameters:
            return jsonify({'error': 'Нет параметров для отображения на графиках'}), 404

        # Собираем ID параметров
        param_ids = [p['id'] for p in graph_parameters]
        param_names = {p['id']: p['name'] for p in graph_parameters}

        # Получаем данные ВСЕХ параметров одним запросом
        raw_data = api.get_parameters_data_batch(param_ids, start, end, step, batch_size=10)

        if not raw_data or 'data' not in raw_data:
            return jsonify({'message': 'Нет данных за указанный период', 'data': []})

        # Форматируем ответ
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
                        'formatted_time': datetime.fromtimestamp(val.get('d')).strftime('%Y-%m-%d %H:%M:%S') if val.get(
                            'd') else None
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
        return jsonify({'error': str(e)}), 500


# Обновите существующий endpoint для использования правильного формата дат
@app.route('/api/parameter/<int:param_id>/history')
def parameter_history_api(param_id):
    """
    API endpoint для получения исторических данных параметра
    """
    if not api or not api.token:
        return jsonify({'error': 'Не удалось аутентифицироваться'}), 401

    try:
        # Получаем параметры из запроса
        start = request.args.get('start')
        end = request.args.get('end')
        step = request.args.get('step', 1, type=int)

        if not start or not end:
            return jsonify({'error': 'Не указаны даты начала и конца'}), 400

        # Получаем исторические данные
        history_data = api.get_parameters_data([param_id], start, end, step)

        if not history_data:
            return jsonify({'error': 'Данные не получены'}), 404

        return jsonify(history_data)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.template_filter('datetime')
def format_datetime(timestamp, dt_format='%d.%m.%Y %H:%M:%S'):
    from datetime import datetime
    if timestamp:
        return datetime.fromtimestamp(int(timestamp)).strftime(dt_format)
    return ''


@app.route('/device/<int:device_id>/table')
def device_detail_table(device_id):
    """
    Страница таблицы архивных данных прибора
    """
    if not api or not api.token:
        return render_template('error.html',
                               error_message="Не удалось аутентифицироваться в Owen Cloud. Проверьте файл .env")

    try:
        # Получаем информацию об устройстве
        device_info = api.get_device_info(device_id)

        return render_template('detail_table.html',
                               device=device_info)

    except Exception as e:
        return render_template('error.html',
                               error_message=f"Ошибка получения данных прибора: {str(e)}")


@app.route('/device/<int:device_id>/archive')
def device_archive(device_id):
    """
    Страница архивных данных прибора
    """
    if not api or not api.token:
        return render_template('error.html',
                               error_message="Не удалось аутентифицироваться в Owen Cloud. Проверьте файл .env")

    try:
        # Получаем информацию об устройстве
        device_info = api.get_device_info(device_id)

        if not device_info:
            return render_template('error.html',
                                   error_message=f"Устройство {device_id} не найдено")

        # Получаем параметры из GET запроса
        start = request.args.get('start')
        end = request.args.get('end')
        step = request.args.get('step', 60, type=int)
        save_to_db = request.args.get('save_to_db') == '1'

        archive_data = None
        error_message = None
        save_result = None

        # ИСПРАВЛЕНО: используем dt.datetime
        from datetime import timedelta
        now = dt.datetime.now()
        end_dt = now
        start_dt = end_dt - timedelta(days=1)

        default_start = start_dt.strftime('%Y-%m-%dT%H:%M')
        default_end = end_dt.strftime('%Y-%m-%dT%H:%M')

        start = start if start else default_start
        end = end if end else default_end

        # Если нужно сохранить в БД
        if save_to_db and db and db.connection:
            try:
                # Преобразуем даты для API
                start_api = start.replace('T', ' ') + ':00' if 'T' in start else start
                end_api = end.replace('T', ' ') + ':00' if 'T' in end else end

                flash(f'Сохранение данных в БД за период {start_api} - {end_api}...', 'info')

                # Сохраняем данные
                stats = db.add_device_archive_data(
                    device_id, api, start_api, end_api, step
                )

                save_result = {
                    'success': True,
                    'records': stats.get('total_records', 0),
                    'parameters': stats.get('parameters_with_data', 0)
                }

                flash(f'Сохранено {save_result["records"]} записей для {save_result["parameters"]} параметров',
                      'success')

            except Exception as e:
                error_message = f"Ошибка сохранения в БД: {str(e)}"
                flash(error_message, 'error')
                logger.error(f"Ошибка сохранения в БД: {e}")

        # Загружаем данные для отображения
        if start and end:
            parameters = device_info.get('parameters', [])
            graph_parameters = [p for p in parameters if p.get('in_graphs') == 1]

            if graph_parameters:
                param_ids = [p['id'] for p in graph_parameters]
                param_names = {p['id']: p['name'] for p in graph_parameters}

                start_api = start.replace('T', ' ') + ':00' if 'T' in start else start
                end_api = end.replace('T', ' ') + ':00' if 'T' in end else end

                raw_data = api.get_parameters_data_batch(param_ids, start_api, end_api, step, batch_size=5)

                if raw_data and 'data' in raw_data and raw_data['data']:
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
                               current_year=dt.datetime.now().year)  # Добавляем current_year

    except Exception as e:
        logger.exception(f"Ошибка получения архивных данных: {e}")
        return render_template('error.html',
                               error_message=f"Ошибка получения архивных данных: {str(e)}")


def prepare_archive_table_data(raw_data, param_names):
    """
    Подготовка данных для таблицы архивных данных

    Args:
        raw_data: Сырые данные от API в формате {'data': [{'id': ..., 'values': [...]}, ...]}
        param_names: Словарь {id: name} для переименования параметров

    Returns:
        dict: Структурированные данные для таблицы
    """
    from datetime import datetime

    if not raw_data or 'data' not in raw_data:
        return None

    # Создаем словарь для группировки данных по времени
    time_groups = {}

    # Обрабатываем данные по параметрам
    for param_item in raw_data['data']:
        param_id = param_item.get('id')
        param_name = param_names.get(param_id, f'param_{param_id}')

        values = param_item.get('values', [])
        for val in values:
            timestamp = val.get('d')
            value = val.get('v')

            if timestamp:
                try:
                    dt = datetime.fromtimestamp(timestamp)

                    # Группируем по времени
                    if timestamp not in time_groups:
                        time_groups[timestamp] = {
                            'datetime': dt,
                            'params': {}
                        }

                    # Добавляем значение параметра
                    time_groups[timestamp]['params'][param_name] = value

                except Exception as e:
                    print(f"Ошибка обработки timestamp {timestamp}: {e}")
                    continue

    if not time_groups:
        return None

    # Сортируем по времени
    sorted_time_groups = dict(sorted(time_groups.items()))

    # Получаем список всех параметров
    all_param_names = sorted(list(param_names.values()))

    return {
        'time_groups': sorted_time_groups,
        'param_names': all_param_names,
        'total_records': len(sorted_time_groups)
    }


@app.route('/debug/api-status')
def debug_api_status():
    """Временный маршрут для отладки состояния API"""
    status = {
        'api_initialized': api is not None,
        'has_token': api.token is not None if api else False,
        'login_configured': api.login is not None if api else False,
    }

    if api and api.token:
        try:
            devices = api.get_devices()
            status['devices_fetched'] = devices is not None
            status['devices_count'] = len(devices) if devices else 0
            status['devices_type'] = str(type(devices)) if devices else None
        except Exception as e:
            status['error'] = str(e)

    return jsonify(status)


# ============= МАРШРУТЫ ДЛЯ АДМИНИСТРИРОВАНИЯ БД =============

@app.route('/admin/db')
def admin_db():
    """
    Страница администрирования базы данных
    """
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

    if db and db.connection:
        # Проверяем существование файла БД
        if os.path.exists(db.db_path):
            db_info['exists'] = True
            db_info['size_mb'] = round(os.path.getsize(db.db_path) / (1024 * 1024), 2)
            # ИСПРАВЛЕНО: используем datetime.datetime если импортировали как dt
            db_info['modified'] = dt.datetime.fromtimestamp(
                os.path.getmtime(db.db_path)
            ).strftime('%d.%m.%Y %H:%M:%S')

            # Получаем статистику
            try:
                # Количество устройств
                db.cursor.execute("SELECT COUNT(*) FROM devices")
                devices_count = db.cursor.fetchone()[0]

                # Количество параметров
                db.cursor.execute("SELECT COUNT(*) FROM parameters")
                params_count = db.cursor.fetchone()[0]

                # Количество параметров для графиков
                db.cursor.execute("SELECT COUNT(*) FROM parameters WHERE in_graphs = 1")
                graph_params_count = db.cursor.fetchone()[0]

                # Количество архивных записей
                db.cursor.execute("SELECT COUNT(*) FROM parameter_data")
                archive_count = db.cursor.fetchone()[0]

                db_info['stats'] = {
                    'devices': devices_count,
                    'parameters': params_count,
                    'graph_parameters': graph_params_count,
                    'archive_records': archive_count
                }

                # Получаем список устройств
                devices_in_db = db.get_devices_with_parameters()

            except Exception as e:
                logger.error(f"Ошибка получения статистики БД: {e}")

    return render_template('admin_db.html',
                           page_title=page_title,
                           db_info=db_info,
                           devices_in_db=devices_in_db,
                           current_year=dt.datetime.now().year)


@app.route('/admin/db/create', methods=['POST'])
def admin_db_create():
    """
    Создание новой базы данных
    """
    global db

    try:
        db_path = get_db_path()

        # Если БД существует, закрываем соединение
        if db:
            db.disconnect()
            db = None

        # Создаем новую БД
        db = create_database(db_path)

        flash(f'База данных {os.path.basename(db_path)} успешно создана', 'success')
        logger.info(f"База данных {db_path} создана")

    except Exception as e:
        flash(f'Ошибка создания БД: {str(e)}', 'error')
        logger.error(f"Ошибка создания БД: {e}")

    return redirect(url_for('admin_db'))


@app.route('/admin/db/delete', methods=['POST'])
def admin_db_delete():
    """
    Удаление файла базы данных
    """
    global db

    try:
        db_path = get_db_path()

        # Закрываем соединение
        if db:
            db.disconnect()
            db = None

        # Удаляем файл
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
    """
    Обновление списка устройств в БД
    """
    if not db or not db.connection:
        flash('База данных не инициализирована', 'error')
        return redirect(url_for('admin_db'))

    if not api or not api.token:
        flash('API не доступен', 'error')
        return redirect(url_for('admin_db'))

    try:
        devices = api.get_devices()
        if not devices:
            flash('Не удалось получить список устройств', 'error')
            return redirect(url_for('admin_db'))

        added = 0
        updated = 0

        for device in devices:
            try:
                # Проверяем существование устройства
                db.cursor.execute("SELECT id FROM devices WHERE id = ?", (device.get('id'),))
                exists = db.cursor.fetchone()

                if exists:
                    # Обновляем
                    db.cursor.execute('''
                        UPDATE devices 
                        SET name = ?, identifier = ?, type = ?, status = ?, updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    ''', (
                        device.get('name', ''),
                        device.get('identifier', ''),
                        device.get('type', ''),
                        device.get('status', ''),
                        device.get('id')
                    ))
                    updated += 1
                else:
                    # Добавляем
                    db.cursor.execute('''
                        INSERT INTO devices (id, name, identifier, type, status)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (
                        device.get('id'),
                        device.get('name', ''),
                        device.get('identifier', ''),
                        device.get('type', ''),
                        device.get('status', '')
                    ))
                    added += 1

                # Добавляем параметры устройства
                device_info = api.get_device_info(device.get('id'))
                if device_info and 'parameters' in device_info:
                    for param in device_info['parameters']:
                        # Проверяем существование параметра
                        db.cursor.execute("SELECT id FROM parameters WHERE id = ?", (param.get('id'),))
                        param_exists = db.cursor.fetchone()

                        if not param_exists:
                            db.cursor.execute('''
                                INSERT INTO parameters 
                                (id, device_id, name, description, code, unit, type, address, access, in_graphs)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ''', (
                                param.get('id'),
                                device.get('id'),
                                param.get('name', ''),
                                param.get('description', ''),
                                param.get('code', ''),
                                param.get('unit', ''),
                                param.get('type', ''),
                                param.get('address', ''),
                                param.get('access', ''),
                                param.get('in_graphs', 0)
                            ))

            except Exception as e:
                logger.error(f"Ошибка обработки устройства {device.get('id')}: {e}")
                continue

        db.connection.commit()
        flash(f'Устройства обновлены: добавлено {added}, обновлено {updated}', 'success')

    except Exception as e:
        flash(f'Ошибка обновления устройств: {str(e)}', 'error')
        logger.error(f"Ошибка обновления устройств: {e}")

    return redirect(url_for('admin_db'))


@app.route('/admin/db/update-all', methods=['POST'])
def admin_db_update_all():
    """
    Обновление всех данных для всех устройств
    """
    if not db or not db.connection:
        flash('База данных не инициализирована', 'error')
        return redirect(url_for('admin_db'))

    if not api or not api.token:
        flash('API не доступен', 'error')
        return redirect(url_for('admin_db'))

    try:
        days_back = int(request.form.get('days_back', 1))
        step = int(request.form.get('step', 60))

        from datetime import datetime, timedelta
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days_back)

        start_str = start_date.strftime('%Y-%m-%d %H:%M:%S')
        end_str = end_date.strftime('%Y-%m-%d %H:%M:%S')

        flash(f'Начато обновление данных за {days_back} дн. с шагом {step} сек...', 'info')

        # Обновляем данные для всех устройств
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
    """
    Удаление устройства из БД
    """
    if not db or not db.connection:
        flash('База данных не инициализирована', 'error')
        return redirect(url_for('admin_db'))

    try:
        if db.delete_device_data(device_id):
            flash(f'Устройство {device_id} и все его данные удалены', 'success')
        else:
            flash(f'Ошибка удаления устройства {device_id}', 'error')
    except Exception as e:
        flash(f'Ошибка: {str(e)}', 'error')

    return redirect(url_for('admin_db'))


@app.route('/admin/db/export')
def admin_db_export():
    """
    Экспорт данных в JSON
    """
    if not db or not db.connection:
        flash('База данных не инициализирована', 'error')
        return redirect(url_for('admin_db'))

    try:
        from datetime import datetime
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
    """
    Детальная статистика по БД
    """
    if not db or not db.connection:
        flash('База данных не инициализирована', 'error')
        return redirect(url_for('admin_db'))

    try:
        stats = {}

        # Статистика по устройствам
        db.cursor.execute('''
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status = 'online' THEN 1 ELSE 0 END) as online,
                SUM(CASE WHEN status != 'online' THEN 1 ELSE 0 END) as offline
            FROM devices
        ''')
        stats['devices'] = dict(db.cursor.fetchone())

        # Статистика по параметрам
        db.cursor.execute('''
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN in_graphs = 1 THEN 1 ELSE 0 END) as for_graphs
            FROM parameters
        ''')
        stats['parameters'] = dict(db.cursor.fetchone())

        # Статистика по архивам
        db.cursor.execute('''
            SELECT 
                COUNT(*) as total_records,
                COUNT(DISTINCT device_id) as devices_with_data,
                COUNT(DISTINCT parameter_id) as parameters_with_data,
                MIN(timestamp) as oldest_data,
                MAX(timestamp) as newest_data
            FROM parameter_data
        ''')
        archive_stats = dict(db.cursor.fetchone())

        # ИСПРАВЛЕНО: используем dt.datetime
        if archive_stats['oldest_data']:
            archive_stats['oldest_data'] = dt.datetime.fromtimestamp(
                archive_stats['oldest_data']
            ).strftime('%d.%m.%Y %H:%M:%S')

        if archive_stats['newest_data']:
            archive_stats['newest_data'] = dt.datetime.fromtimestamp(
                archive_stats['newest_data']
            ).strftime('%d.%m.%Y %H:%M:%S')

        stats['archive'] = archive_stats

        # Топ устройств по количеству данных
        db.cursor.execute('''
            SELECT 
                d.id, d.name,
                COUNT(pd.id) as records_count,
                MIN(pd.timestamp) as first_record,
                MAX(pd.timestamp) as last_record
            FROM devices d
            LEFT JOIN parameter_data pd ON d.id = pd.device_id
            GROUP BY d.id
            ORDER BY records_count DESC
            LIMIT 10
        ''')
        stats['top_devices'] = [dict(row) for row in db.cursor.fetchall()]

        return jsonify(stats)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    # Загружаем переменные окружения
    from dotenv import load_dotenv

    load_dotenv()

    # Получаем настройки из .env
    debug_mode = os.getenv('DEBUG', 'False').lower() in ('true', '1', 't')
    port = int(os.getenv('PORT', 5000))

    if not api or not api.token:
        print("ВНИМАНИЕ: API не инициализирован корректно!")
        print("Создайте файл .env с переменными:")
        print("OWEN_CLOUD_LOGIN=ваш_логин")
        print("OWEN_CLOUD_PASSWORD=ваш_пароль")

    app.run(debug=debug_mode, port=port)
