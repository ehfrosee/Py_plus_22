"""
Модуль для работы с API Owen Cloud
HW24
"""
import os
from dotenv import load_dotenv
import requests
import json
import pandas as pd
from typing import List, Optional, Dict, Any
from datetime import datetime
import time
import logging

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class OwenCloudAPI:
    def __init__(self, login=None, password=None):
        """
        Инициализация API Owen Cloud
        """
        # Загружаем переменные окружения из .env файла
        load_dotenv()

        self.base_url = "https://api.owencloud.ru/v1"
        self.token = None
        self.request_delay = 0.5  # Увеличил задержку
        self.max_retries = 3  # Максимальное количество попыток

        # Получаем логин и пароль из переменных окружения или аргументов
        self.login = login or os.getenv('OWEN_CLOUD_LOGIN')
        self.password = password or os.getenv('OWEN_CLOUD_PASSWORD')

        if self.login and self.password:
            logger.info(f"Логин загружен: {self.login[:5]}...")
            self.authenticate()
        else:
            logger.warning("Внимание: Логин и пароль не установлены!")
            logger.info("Создайте файл .env с переменными OWEN_CLOUD_LOGIN и OWEN_CLOUD_PASSWORD")

    def authenticate(self, login=None, password=None):
        """
        Аутентификация в Owen Cloud
        """
        if login and password:
            self.login = login
            self.password = password
        elif not self.login or not self.password:
            logger.error("Ошибка: Логин и пароль не установлены!")
            return False

        logger.info(f"Попытка аутентификации для пользователя: {self.login[:5]}...")

        for attempt in range(self.max_retries):
            try:
                # Пробуем разные эндпоинты для аутентификации
                auth_endpoints = [
                    f"{self.base_url}/auth/open/",
                    f"{self.base_url}/auth/login",
                    f"{self.base_url}/auth"
                ]

                for endpoint in auth_endpoints:
                    try:
                        data = json.dumps({'login': self.login, 'password': self.password})
                        logger.info(f"Попытка аутентификации через {endpoint}")
                        response = requests.post(endpoint, data=data, timeout=30)

                        if response.status_code == 200:
                            answer = response.json()
                            if "token" in answer:
                                self.token = "Bearer " + answer["token"]
                                logger.info("Аутентификация успешна!")
                                return True
                            elif "access_token" in answer:
                                self.token = "Bearer " + answer["access_token"]
                                logger.info("Аутентификация успешна (access_token)!")
                                return True
                    except Exception as e:
                        logger.warning(f"Ошибка при попытке {endpoint}: {e}")
                        continue

                # Если дошли сюда, значит все попытки не удались
                logger.error(f"Не удалось аутентифицироваться после {attempt + 1} попыток")
                if attempt < self.max_retries - 1:
                    time.sleep(2)  # Ждем перед следующей попыткой

            except Exception as e:
                logger.error(f"Исключение при аутентификации (попытка {attempt + 1}): {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(2)

        return False

    def _make_request(self, endpoint, data=None, method='POST', retry_count=0):
        """
        Универсальный метод для выполнения запросов к API
        """
        time.sleep(self.request_delay)

        if not self.token:
            logger.warning("Токен не установлен")
            return None

        headers = {
            'Authorization': self.token,
            'Content-Type': 'application/json'
        }

        try:
            # Убираем лишние слеши
            if endpoint.startswith('/'):
                endpoint = endpoint[1:]

            # Формируем URL
            if endpoint.startswith('http'):
                url = endpoint
            else:
                url = f"{self.base_url}/{endpoint}"

            logger.debug(f"Запрос к: {url}")
            if data:
                logger.debug(f"Данные запроса: {data}")

            if method.upper() == 'POST':
                response = requests.post(url, headers=headers, json=data, timeout=30)
            elif method.upper() == 'GET':
                response = requests.get(url, headers=headers, params=data, timeout=30)
            else:
                raise ValueError(f"Unsupported method: {method}")

            logger.debug(f"Статус ответа: {response.status_code}")

            if response.status_code == 200:
                return response.json()
            elif response.status_code == 401:
                logger.warning("Токен устарел. Попытка повторной аутентификации...")
                if self.authenticate() and retry_count < self.max_retries:
                    return self._make_request(endpoint, data, method, retry_count + 1)
                else:
                    logger.error("Не удалось обновить токен")
                    return None
            elif response.status_code == 404:
                logger.warning(f"Endpoint не найден: {endpoint}")
                return None
            elif response.status_code == 500:
                logger.error(f"Серверная ошибка (500) для {endpoint}")
                if retry_count < self.max_retries:
                    logger.info(f"Повторная попытка {retry_count + 1}/{self.max_retries} через 2 секунды...")
                    time.sleep(2)
                    return self._make_request(endpoint, data, method, retry_count + 1)
                else:
                    return None
            else:
                logger.error(f"Ошибка запроса {endpoint}: {response.status_code}")
                if response.text:
                    logger.error(f"Ответ сервера: {response.text[:200]}")
                return None

        except requests.exceptions.Timeout:
            logger.error(f"Таймаут при выполнении запроса {endpoint}")
            if retry_count < self.max_retries:
                logger.info(f"Повторная попытка {retry_count + 1}/{self.max_retries}...")
                return self._make_request(endpoint, data, method, retry_count + 1)
            return None
        except Exception as e:
            logger.error(f"Исключение при выполнении запроса {endpoint}: {e}")
            return None

    def get_devices(self):
        """
        Получение списка устройств

        Пробует различные эндпоинты для получения списка устройств
        """
        # Список эндпоинтов для пробования
        endpoints_to_try = [
            ('POST', 'device/index', {}),
            ('POST', 'device/list', {}),
            ('GET', 'devices', {}),
            ('GET', 'device', {}),
            ('POST', 'device/index', {'filter': ''}),
            ('POST', 'device/index', {'page': 1, 'limit': 100}),
        ]

        for method, endpoint, params in endpoints_to_try:
            logger.info(f"Попытка получения устройств через {method} {endpoint}")
            try:
                if method == 'POST':
                    result = self._make_request(endpoint, params)
                else:
                    result = self._make_request(endpoint, params, method='GET')

                if result:
                    # Обрабатываем различные форматы ответа
                    if isinstance(result, list):
                        logger.info(f"Получено устройств (список): {len(result)}")
                        return result
                    elif isinstance(result, dict):
                        # Проверяем различные возможные ключи
                        if 'data' in result and isinstance(result['data'], list):
                            logger.info(f"Получено устройств (data): {len(result['data'])}")
                            return result['data']
                        elif 'devices' in result and isinstance(result['devices'], list):
                            logger.info(f"Получено устройств (devices): {len(result['devices'])}")
                            return result['devices']
                        elif 'items' in result and isinstance(result['items'], list):
                            logger.info(f"Получено устройств (items): {len(result['items'])}")
                            return result['items']
                        elif 'result' in result and isinstance(result['result'], list):
                            logger.info(f"Получено устройств (result): {len(result['result'])}")
                            return result['result']
                        else:
                            # Возможно, ответ - это объект устройства
                            if 'id' in result:
                                logger.info("Получен объект одного устройства")
                                return [result]
            except Exception as e:
                logger.error(f"Ошибка при попытке {endpoint}: {e}")
                continue

        logger.error("Не удалось получить список устройств ни через один эндпоинт")
        return []

    def get_device_info(self, device_id):
        """
        Получение информации об устройстве
        """
        # Попробуем разные форматы
        endpoints_to_try = [
            ('POST', f'device/info/{device_id}', {}),
            ('GET', f'device/{device_id}', {}),
            ('POST', f'device/index/{device_id}', {}),
            ('GET', f'device/info/{device_id}', {}),
        ]

        for method, endpoint, params in endpoints_to_try:
            logger.info(f"Попытка получить информацию об устройстве через {method} {endpoint}")
            try:
                if method == 'POST':
                    result = self._make_request(endpoint, params)
                else:
                    result = self._make_request(endpoint, params, method='GET')

                if result:
                    # Проверяем, содержит ли результат данные об устройстве
                    if isinstance(result, dict):
                        if 'id' in result or 'name' in result:
                            return result
                        elif 'data' in result and isinstance(result['data'], dict):
                            return result['data']
            except Exception as e:
                logger.error(f"Ошибка при попытке {endpoint}: {e}")
                continue

        # Если не нашли через прямые запросы, пробуем получить через список всех устройств
        logger.info(f"Пробуем найти устройство {device_id} в общем списке...")
        devices = self.get_devices()
        if devices:
            for device in devices:
                if device.get('id') == device_id:
                    logger.info(f"Устройство {device_id} найдено в общем списке")
                    return device

        logger.error(f"Не удалось получить информацию об устройстве {device_id}")
        return None

    def get_device_lastdates(self, device_id):
        """
        Получение последних дат данных устройства
        """
        endpoints_to_try = [
            ('POST', f'device/last-dates/{device_id}', {}),
            ('GET', f'device/{device_id}/last-dates', {}),
            ('POST', f'device/lastdates/{device_id}', {}),
            ('GET', f'device/{device_id}/lastdates', {}),
            ('POST', 'device/last-dates', {'id': device_id}),
        ]

        for method, endpoint, params in endpoints_to_try:
            logger.debug(f"Попытка получить последние даты через {method} {endpoint}")
            try:
                if method == 'POST':
                    result = self._make_request(endpoint, params)
                else:
                    result = self._make_request(endpoint, params, method='GET')

                if result:
                    return result
            except Exception as e:
                logger.debug(f"Ошибка при попытке {endpoint}: {e}")
                continue

        logger.warning(f"Не удалось получить последние даты для устройства {device_id}")
        return None

    def get_parameters_lastdata(self, parameter_ids):
        """
        Получение последних данных параметров
        """
        if not self.token:
            logger.error("Токен не установлен")
            return {}

        if isinstance(parameter_ids, (list, tuple)):
            ids = parameter_ids
        else:
            ids = [parameter_ids]

        endpoints_to_try = [
            ('POST', 'parameters/last-data', {"ids": ids}),
            ('POST', 'parameter/last-data', {"ids": ids}),
            ('GET', 'parameters/last-data', {"ids": ids}),
        ]

        for method, endpoint, params in endpoints_to_try:
            try:
                if method == 'POST':
                    result = self._make_request(endpoint, params)
                else:
                    result = self._make_request(endpoint, params, method='GET')

                if result:
                    return result
            except Exception as e:
                logger.debug(f"Ошибка при попытке {endpoint}: {e}")
                continue

        logger.warning("Не удалось получить последние данные параметров")
        return {}

    def get_parameters_data(self, parameter_ids, start, end, step=1):
        """
        Получение исторических данных параметров
        """
        if not self.token:
            logger.error("Токен не установлен")
            return {}

        # Преобразуем формат даты если нужно
        start_formatted = self._format_datetime(start)
        end_formatted = self._format_datetime(end)

        if isinstance(parameter_ids, (list, tuple)):
            ids = parameter_ids
        else:
            ids = [parameter_ids]

        data = {
            "ids": ids,
            'start': start_formatted,
            'end': end_formatted,
            'step': step
        }

        logger.info(f"Запрос архивных данных: {len(ids)} параметров с {start_formatted} по {end_formatted}")

        endpoints_to_try = [
            ('POST', 'parameters/data', data),
            ('POST', 'parameter/data', data),
            ('POST', 'parameters/history', data),
            ('POST', 'parameters/values', data),
        ]

        for method, endpoint, params in endpoints_to_try:
            try:
                result = self._make_request(endpoint, params)
                if result:
                    return result
            except Exception as e:
                logger.debug(f"Ошибка при попытке {endpoint}: {e}")
                continue

        logger.warning("Не удалось получить исторические данные параметров")
        return {}

    def _format_datetime(self, dt_string):
        """
        Преобразование даты в формат 'YYYY-MM-DD HH:MM:SS'
        """
        try:
            # Если уже правильный формат
            if ' ' in dt_string and dt_string.count(':') == 2:
                return dt_string

            # Если формат 'YYYY-MM-DDTHH:MM'
            if 'T' in dt_string:
                # Добавляем секунды если нужно
                if dt_string.count(':') == 1:
                    dt_string = dt_string + ':00'
                # Заменяем T на пробел
                return dt_string.replace('T', ' ')

            # Если только дата
            if ':' not in dt_string:
                return dt_string + ' 00:00:00'

            return dt_string
        except Exception as e:
            logger.error(f"Ошибка форматирования даты {dt_string}: {e}")
            return dt_string

    def get_parameters_data_batch(self, parameter_ids, start, end, step=1, batch_size=10):
        """
        Получение исторических данных параметров батчами
        """
        if not parameter_ids:
            return {'data': []}

        all_data = {'data': []}

        for i in range(0, len(parameter_ids), batch_size):
            batch = parameter_ids[i:i + batch_size]
            logger.info(f"Запрос батча {i // batch_size + 1}: {len(batch)} параметров")

            batch_data = self.get_parameters_data(batch, start, end, step)

            if batch_data:
                # Обрабатываем различные форматы ответа
                if isinstance(batch_data, dict):
                    if 'data' in batch_data:
                        for param_data in batch_data['data']:
                            if 'values' in param_data:
                                all_data['data'].append({
                                    'id': param_data.get('id'),
                                    'values': param_data.get('values', [])
                                })
                    elif 'id' in batch_data and 'values' in batch_data:
                        all_data['data'].append({
                            'id': batch_data.get('id'),
                            'values': batch_data.get('values', [])
                        })
                elif isinstance(batch_data, list):
                    for param_data in batch_data:
                        if isinstance(param_data, dict):
                            all_data['data'].append({
                                'id': param_data.get('id'),
                                'values': param_data.get('values', [])
                            })

            if i + batch_size < len(parameter_ids):
                time.sleep(0.5)

        return all_data

    def get_parameter_archive(self, parameter_id, start_date, end_date, step=1):
        """
        Получение архивных данных для одного параметра
        """
        return self.get_parameters_data([parameter_id], start_date, end_date, step)

    def get_device_archive_data(self, device_id, start_date, end_date, step=1):
        """
        Получение архивных данных для всех параметров устройства
        """
        device_info = self.get_device_info(device_id)
        if not device_info or 'parameters' not in device_info:
            logger.error(f"Не удалось получить параметры устройства {device_id}")
            return None

        parameters = device_info.get('parameters', [])
        graph_parameters = [p for p in parameters if p.get('in_graphs') == 1]

        if not graph_parameters:
            logger.warning(f"Устройство {device_id} не имеет параметров с in_graphs=1")
            return {'data': []}

        param_ids = [p['id'] for p in graph_parameters]

        return self.get_parameters_data_batch(param_ids, start_date, end_date, step)


# Создаем глобальный объект API
try:
    api = OwenCloudAPI()

    # Проверка инициализации
    if api and api.token:
        logger.info("API инициализирован успешно")
        # Тестовая проверка - попробуем получить список устройств
        devices = api.get_devices()
        if devices:
            logger.info(f"Получено устройств: {len(devices)}")
            if len(devices) > 0:
                logger.info(f"Первое устройство: ID={devices[0].get('id')}, Name={devices[0].get('name')}")
        else:
            logger.warning("Не удалось получить список устройств при инициализации")
            logger.info("Это может быть связано с временными проблемами API или неправильными учетными данными")
    else:
        logger.warning("ВНИМАНИЕ: API не инициализирован корректно!")
        logger.info("Проверьте логин и пароль в файле .env")
        api = None

except Exception as e:
    logger.error(f"Ошибка при инициализации API: {e}")
    api = None