"""
Flask приложение для отображения данных из Owen Cloud
"""
import datetime
import os
from flask import Flask, render_template, request, jsonify
from owencloud_api import api

app = Flask(__name__)


@app.route('/')
def index():
    """
    Главная страница - список приборов
    """
    if not api or not api.token:
        return render_template('error.html',
                               error_message="Не удалось аутентифицироваться в Owen Cloud. Проверьте файл .env")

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

        return render_template('index.html', devices=device_list)

    except Exception as e:
        return render_template('error.html',
                               error_message=f"Ошибка получения данных: {str(e)}")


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

        # Получаем параметры из GET запроса (если есть)
        start = request.args.get('start')
        end = request.args.get('end')
        step = request.args.get('step', 1, type=int)

        archive_data = None
        error_message = None

        # ВСЕГДА устанавливаем даты по умолчанию
        from datetime import datetime, timedelta
        now = datetime.now()
        end_dt = now
        start_dt = end_dt - timedelta(days=1)

        # Форматируем для input type="datetime-local"
        default_start = start_dt.strftime('%Y-%m-%dT%H:%M')
        default_end = end_dt.strftime('%Y-%m-%dT%H:%M')

        # Используем переданные значения или значения по умолчанию
        start = start if start else default_start
        end = end if end else default_end

        # Получаем данные (всегда при наличии дат)
        if start and end:
            # Фильтруем параметры с in_graphs=1
            parameters = device_info.get('parameters', [])
            graph_parameters = [p for p in parameters if p.get('in_graphs') == 1]

            if graph_parameters:
                param_ids = [p['id'] for p in graph_parameters]
                param_names = {p['id']: p['name'] for p in graph_parameters}

                print(f"Запрос архивных данных для {len(param_ids)} параметров...")
                print(f"ID параметров: {param_ids}")

                # Получаем данные ВСЕХ параметров
                raw_data = api.get_parameters_data_batch(param_ids, start, end, step, batch_size=5)

                if raw_data and 'data' in raw_data and raw_data['data']:
                    # Обрабатываем данные для таблицы
                    archive_data = prepare_archive_table_data(raw_data, param_names)
                    if archive_data:
                        print(f"Получено {archive_data['total_records']} записей")
                    else:
                        error_message = "Нет данных для отображения"
                else:
                    error_message = "Нет данных за указанный период"
                    print("Нет данных в ответе API")
            else:
                error_message = "Нет параметров для отображения на графиках"
                print(f"У устройства {device_id} нет параметров с in_graphs=1")

        return render_template('detail_table.html',
                               device=device_info,
                               start=start,
                               end=end,
                               step=step,
                               archive_data=archive_data,
                               error_message=error_message)

    except Exception as e:
        print(f"Ошибка получения архивных данных: {str(e)}")
        import traceback
        traceback.print_exc()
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
