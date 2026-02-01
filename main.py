"""
Flask приложение для отображения данных из Owen Cloud
"""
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
        # print(devices)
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
        history_data = api.get_parameters_data(
            [param_id], start, end, step
        )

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
