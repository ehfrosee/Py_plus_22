"""
Модуль для работы с API Owen Cloud
"""
import os
from dotenv import load_dotenv
import requests
import json


class OwenCloudAPI:
    def __init__(self, login=None, password=None):
        """
        Инициализация API Owen Cloud
        """
        # Загружаем переменные окружения из .env файла
        load_dotenv()

        self.base_url = "https://api.owencloud.ru/v1"
        self.token = None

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

    def get_devices(self):
        """
        Получение списка устройств
        """
        if not self.token:
            print("Токен не установлен. Попытка повторной аутентификации...")
            if not self.authenticate():
                print("Не удалось аутентифицироваться!")
                return []

        headers = {'Authorization': self.token}
        data = json.dumps({'filter': ''})

        try:
            response = requests.post(f"{self.base_url}/device/index/",
                                     data=data, headers=headers)

            if response.status_code == 200:
                return json.loads(response.text)
            elif response.status_code == 401:
                print("Токен устарел. Попытка повторной аутентификации...")
                if self.authenticate():
                    return self.get_devices()  # Рекурсивный вызов после повторной аутентификации
            else:
                print(f"Ошибка получения списка устройств: {response.status_code}")
                return []

        except Exception as e:
            print(f"Исключение при получении устройств: {e}")
            return []

    def get_device_info(self, device_id):
        """
        Получение информации об устройстве
        """
        if not self.token:
            print("Токен не установлен")
            return {}

        headers = {'Authorization': self.token}
        data = json.dumps({'filter': ''})

        try:
            response = requests.post(f"{self.base_url}/device/{device_id}",
                                     data=data, headers=headers)

            if response.status_code == 200:
                return json.loads(response.text)
            elif response.status_code == 401:
                print("Токен устарел")
                if self.authenticate():
                    return self.get_device_info(device_id)
            return {}

        except Exception as e:
            print(f"Исключение при получении информации об устройстве: {e}")
            return {}

    def get_device_lastdates(self, device_id):
        """
        Получение последних дат данных устройства
        """
        if not self.token:
            print("Токен не установлен")
            return {}

        headers = {'Authorization': self.token}
        data = json.dumps({'filter': ''})

        try:
            response = requests.post(f"{self.base_url}/device/last-dates/{device_id}",
                                     data=data, headers=headers)

            if response.status_code == 200:
                return json.loads(response.text)
            return {}

        except Exception as e:
            print(f"Исключение при получении последних дат: {e}")
            return {}

    def get_parameters_lastdata(self, parameter_ids):
        """
        Получение последних данных параметров
        """
        if not self.token:
            print("Токен не установлен")
            return {}

        headers = {'Authorization': self.token}

        if isinstance(parameter_ids, (list, tuple)):
            ids = parameter_ids
        else:
            ids = [parameter_ids]

        data = json.dumps({"ids": ids})

        try:
            response = requests.post(f"{self.base_url}/parameters/last-data/",
                                     data=data, headers=headers)

            if response.status_code == 200:
                return json.loads(response.text)
            return {}

        except Exception as e:
            print(f"Исключение при получении последних данных параметров: {e}")
            return {}

    def get_parameters_data(self, parameter_ids, start, end, step=1):
        """
        Получение исторических данных параметров
        """
        if not self.token:
            print("Токен не установлен")
            return {}

        headers = {'Authorization': self.token}

        if isinstance(parameter_ids, (list, tuple)):
            ids = parameter_ids
        else:
            ids = [parameter_ids]

        data = json.dumps({
            "ids": ids,
            'start': start,
            'end': end,
            'step': step
        })

        try:
            response = requests.post(f"{self.base_url}/parameters/data/",
                                     data=data, headers=headers)

            if response.status_code == 200:
                return json.loads(response.text)
            return {}

        except Exception as e:
            print(f"Исключение при получении исторических данных: {e}")
            return {}


# Создаем глобальный объект API
# Логин и пароль будут загружены из .env файла
try:
    api = OwenCloudAPI()
except Exception as e:
    print(f"Ошибка при инициализации API: {e}")
    api = None
