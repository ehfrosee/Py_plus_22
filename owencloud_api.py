"""
Модуль для работы с API Owen Cloud
"""
import os
from dotenv import load_dotenv
import requests
import json
import pandas as pd
from typing import List, Optional, Dict
from datetime import datetime
import time


class OwenCloudAPI:
    def __init__(self, login=None, password=None):
        """
        Инициализация API Owen Cloud
        """
        # Загружаем переменные окружения из .env файла
        load_dotenv()

        self.base_url = "https://api.owencloud.ru/v1"
        self.token = None
        self.request_delay = 0.1

        # Получаем логин и пароль из переменных окружения или аргументов
        self.login = login or os.getenv('OWEN_CLOUD_LOGIN')
        self.password = password or os.getenv('OWEN_CLOUD_PASSWORD')

        if self.login and self.password:
            print(f"Логин загружен: {self.login[:5]}...")
            self.authenticate()
        else:
            print("Внимание: Логин и пароль не установлены!")
            print("Создайте файл .env с переменными OWEN_CLOUD_LOGIN и OWEN_CLOUD_PASSWORD")

    def authenticate(self, login=None, password=None):
        """
        Аутентификация в Owen Cloud
        """
        if login and password:
            self.login = login
            self.password = password
        elif not self.login or not self.password:
            print("Ошибка: Логин и пароль не установлены!")
            return False

        print(f"Попытка аутентификации для пользователя: {self.login[:5]}...")

        try:
            data = json.dumps({'login': self.login, 'password': self.password})
            response = requests.post(f"{self.base_url}/auth/open/", data=data)

            if response.status_code == 200:
                answer = json.loads(response.text)
                self.token = "Bearer " + answer["token"]
                print("Аутентификация успешна!")
                return True
            else:
                print(f"Ошибка аутентификации: {response.status_code}")
                print(f"Ответ сервера: {response.text[:100]}")
                return False

        except Exception as e:
            print(f"Исключение при аутентификации: {e}")
            return False

    def _make_request(self, endpoint, data=None, method='POST'):
        """
        Универсальный метод для выполнения запросов к API
        """
        time.sleep(self.request_delay)

        if not self.token:
            print("Токен не установлен")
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

            print(f"Запрос к: {url}")

            if method.upper() == 'POST':
                response = requests.post(url, headers=headers, json=data)
            elif method.upper() == 'GET':
                response = requests.get(url, headers=headers, params=data)
            else:
                raise ValueError(f"Unsupported method: {method}")

            print(f"Статус ответа: {response.status_code}")

            if response.status_code == 200:
                return response.json()
            elif response.status_code == 401:
                print("Токен устарел. Попытка повторной аутентификации...")
                if self.authenticate():
                    return self._make_request(endpoint, data, method)
            elif response.status_code == 404:
                print(f"Endpoint не найден: {endpoint}")
                # Попробуем альтернативный формат для некоторых endpoints
                if 'device/' in endpoint and '/last-dates/' not in endpoint:
                    print("Пробуем альтернативный формат запроса...")
                    return self._try_alternative_device_request(endpoint, data, method)
            else:
                print(f"Ошибка запроса {endpoint}: {response.status_code}")
                print(f"Ответ сервера: {response.text[:200]}")
                return None

        except Exception as e:
            print(f"Исключение при выполнении запроса {endpoint}: {e}")
            return None

    def _try_alternative_device_request(self, endpoint, data, method):
        """
        Попытка альтернативного формата запроса для device endpoints
        """
        # Извлекаем device_id из endpoint
        parts = endpoint.split('/')
        if len(parts) >= 2 and parts[0] == 'device':
            device_id = parts[1]

            # Попробуем разные варианты endpoints
            alternative_endpoints = [
                f"device/{device_id}",
                f"device/index/{device_id}",
                f"device/info/{device_id}"
            ]

            for alt_endpoint in alternative_endpoints:
                print(f"Пробуем альтернативный endpoint: {alt_endpoint}")
                result = self._make_request(alt_endpoint, data, method)
                if result:
                    return result

        return None

    def get_devices(self):
        """
        Получение списка устройств
        """
        return self._make_request('device/index', {'filter': ''})

    def get_device_info(self, device_id):
        """
        Получение информации об устройстве
        Внимание: API может требовать другой формат!
        """
        # Попробуем разные форматы
        endpoints_to_try = [
            f'device/{device_id}',
            f'device/index/{device_id}',
            f'device/info/{device_id}',
            'device/index'  # Получаем все и фильтруем
        ]

        for endpoint in endpoints_to_try:
            print(f"Попытка получить информацию об устройстве через {endpoint}")

            if endpoint == 'device/index':
                # Получаем все устройства и фильтруем
                all_devices = self._make_request(endpoint, {'filter': ''})
                if all_devices:
                    for device in all_devices:
                        if device.get('id') == device_id:
                            # Для получения полной информации нужно сделать отдельный запрос
                            return self._make_request(f'device/{device_id}', {'filter': ''})
            else:
                result = self._make_request(endpoint, {'filter': ''})
                if result:
                    return result

        print(f"Не удалось получить информацию об устройстве {device_id}")
        return None

    def get_device_lastdates(self, device_id):
        """
        Получение последних дат данных устройства
        """
        # Попробуем разные форматы
        endpoints_to_try = [
            f'device/last-dates/{device_id}',
            f'device/{device_id}/last-dates',
            f'device/lastdates/{device_id}',
            f'device/{device_id}/lastdates'
        ]

        for endpoint in endpoints_to_try:
            print(f"Попытка получить последние даты через {endpoint}")
            result = self._make_request(endpoint, {'filter': ''})
            if result:
                return result

        print(f"Не удалось получить последние даты для устройства {device_id}")
        return None

    def get_parameters_lastdata(self, parameter_ids):
        """
        Получение последних данных параметров
        """
        if not self.token:
            print("Токен не установлен")
            return {}

        if isinstance(parameter_ids, (list, tuple)):
            ids = parameter_ids
        else:
            ids = [parameter_ids]

        return self._make_request('parameters/last-data', {"ids": ids})

    def get_parameters_data(self, parameter_ids, start, end, step=1):
        """
        Получение исторических данных параметров
        """
        if not self.token:
            print("Токен не установлен")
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

        print(f"Запрос архивных данных: {len(ids)} параметров с {start_formatted} по {end_formatted}")

        return self._make_request('parameters/data', data)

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
            print(f"Ошибка форматирования даты {dt_string}: {e}")
            return dt_string

    # Другие методы остаются без изменений
    def get_parameters_data_batch(self, parameter_ids, start, end, step=1, batch_size=10):
        """
        Получение исторических данных параметров батчами
        """
        if not parameter_ids:
            return {}

        all_data = {'data': []}

        for i in range(0, len(parameter_ids), batch_size):
            batch = parameter_ids[i:i + batch_size]
            print(f"Запрос батча {i // batch_size + 1}: {len(batch)} параметров")

            batch_data = self.get_parameters_data(batch, start, end, step)

            # ИСПРАВЛЕНИЕ: Сохраняем структуру с id параметра
            if batch_data:
                for param_data in batch_data:
                    if 'values' in param_data:
                        all_data['data'].append({
                            'id': param_data['id'],
                            'values': param_data['values']
                        })

            if i + batch_size < len(parameter_ids):
                time.sleep(0.5)

        return all_data

# Создаем глобальный объект API
try:
    api = OwenCloudAPI()

    # Тестовая проверка
    if api and api.token:
        print(f"API инициализирован успешно")
        # Попробуем получить список устройств для проверки
        devices = api.get_devices()
        if devices:
            print(f"Получено устройств: {len(devices)}")
            if len(devices) > 0:
                print(f"Первое устройство: ID={devices[0].get('id')}, Name={devices[0].get('name')}")
    else:
        print("ВНИМАНИЕ: API не инициализирован корректно!")
        print("Проверьте логин и пароль в файле .env")
        api = None

except Exception as e:
    print(f"Ошибка при инициализации API: {e}")
    api = None