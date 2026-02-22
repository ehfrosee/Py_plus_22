"""
Модуль для работы с SQLite базой данных устройств Owen Cloud
"""
import sqlite3
import os
import json
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any
import logging

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class OwenCloudDatabase:
    """
    Класс для управления базой данных SQLite для хранения данных устройств Owen Cloud
    """
    
    def __init__(self, db_path: str = 'owencloud_data.db'):
        """
        Инициализация подключения к базе данных
        
        Args:
            db_path: путь к файлу базы данных SQLite
        """
        self.db_path = db_path
        self.connection = None
        self.cursor = None
        
    def connect(self) -> None:
        """Установка соединения с базой данных"""
        try:
            self.connection = sqlite3.connect(self.db_path)
            self.connection.row_factory = sqlite3.Row  # Для доступа по имени колонки
            self.cursor = self.connection.cursor()
            logger.info(f"Подключение к БД {self.db_path} установлено")
        except sqlite3.Error as e:
            logger.error(f"Ошибка подключения к БД: {e}")
            raise
    
    def disconnect(self) -> None:
        """Закрытие соединения с базой данных"""
        if self.connection:
            self.connection.close()
            logger.info("Соединение с БД закрыто")
    
    def create_tables(self) -> None:
        """
        Создание всех необходимых таблиц в базе данных
        """
        if not self.connection:
            self.connect()
        
        try:
            # Таблица устройств
            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS devices (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    identifier TEXT,
                    type TEXT,
                    status TEXT,
                    model TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Таблица параметров
            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS parameters (
                    id INTEGER PRIMARY KEY,
                    device_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT,
                    code TEXT,
                    unit TEXT,
                    type TEXT,
                    address TEXT,
                    access TEXT,
                    in_graphs BOOLEAN DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
                )
            ''')
            
            # Таблица архивных данных параметров
            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS parameter_data (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    parameter_id INTEGER NOT NULL,
                    device_id INTEGER NOT NULL,
                    timestamp INTEGER NOT NULL,
                    value REAL,
                    formatted_time TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (parameter_id) REFERENCES parameters(id) ON DELETE CASCADE,
                    FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
                )
            ''')
            
            # Индексы для оптимизации запросов
            self.cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_parameter_data_parameter_id 
                ON parameter_data(parameter_id)
            ''')
            
            self.cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_parameter_data_device_id 
                ON parameter_data(device_id)
            ''')
            
            self.cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_parameter_data_timestamp 
                ON parameter_data(timestamp)
            ''')
            
            self.cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_parameters_device_id 
                ON parameters(device_id)
            ''')
            
            self.cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_parameters_in_graphs 
                ON parameters(in_graphs)
            ''')
            
            self.connection.commit()
            logger.info("Таблицы успешно созданы")
            
        except sqlite3.Error as e:
            logger.error(f"Ошибка создания таблиц: {e}")
            self.connection.rollback()
            raise
    
    def add_device(self, device_data: Dict[str, Any]) -> int:
        """
        Добавление или обновление информации об устройстве
        
        Args:
            device_data: словарь с данными устройства
            
        Returns:
            int: ID устройства
        """
        try:
            # Проверяем существование устройства
            self.cursor.execute(
                "SELECT id FROM devices WHERE id = ?",
                (device_data.get('id'),)
            )
            existing = self.cursor.fetchone()
            
            if existing:
                # Обновляем существующее устройство
                self.cursor.execute('''
                    UPDATE devices 
                    SET name = ?, identifier = ?, type = ?, status = ?, 
                        model = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (
                    device_data.get('name', ''),
                    device_data.get('identifier', ''),
                    device_data.get('type', ''),
                    device_data.get('status', ''),
                    device_data.get('model', ''),
                    device_data.get('id')
                ))
                logger.info(f"Устройство ID {device_data.get('id')} обновлено")
            else:
                # Добавляем новое устройство
                self.cursor.execute('''
                    INSERT INTO devices (id, name, identifier, type, status, model)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    device_data.get('id'),
                    device_data.get('name', ''),
                    device_data.get('identifier', ''),
                    device_data.get('type', ''),
                    device_data.get('status', ''),
                    device_data.get('model', '')
                ))
                logger.info(f"Устройство ID {device_data.get('id')} добавлено")
            
            self.connection.commit()
            return device_data.get('id')
            
        except sqlite3.Error as e:
            logger.error(f"Ошибка добавления устройства: {e}")
            self.connection.rollback()
            raise
    
    def add_parameter(self, device_id: int, param_data: Dict[str, Any]) -> int:
        """
        Добавление или обновление информации о параметре
        
        Args:
            device_id: ID устройства
            param_data: словарь с данными параметра
            
        Returns:
            int: ID параметра
        """
        try:
            param_id = param_data.get('id')
            
            # Проверяем существование параметра
            self.cursor.execute(
                "SELECT id FROM parameters WHERE id = ?",
                (param_id,)
            )
            existing = self.cursor.fetchone()
            
            if existing:
                # Обновляем существующий параметр
                self.cursor.execute('''
                    UPDATE parameters 
                    SET name = ?, description = ?, code = ?, unit = ?, 
                        type = ?, address = ?, access = ?, in_graphs = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (
                    param_data.get('name', ''),
                    param_data.get('description', ''),
                    param_data.get('code', ''),
                    param_data.get('unit', ''),
                    param_data.get('type', ''),
                    param_data.get('address', ''),
                    param_data.get('access', ''),
                    param_data.get('in_graphs', 0),
                    param_id
                ))
                logger.info(f"Параметр ID {param_id} обновлен")
            else:
                # Добавляем новый параметр
                self.cursor.execute('''
                    INSERT INTO parameters 
                    (id, device_id, name, description, code, unit, type, address, access, in_graphs)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    param_id,
                    device_id,
                    param_data.get('name', ''),
                    param_data.get('description', ''),
                    param_data.get('code', ''),
                    param_data.get('unit', ''),
                    param_data.get('type', ''),
                    param_data.get('address', ''),
                    param_data.get('access', ''),
                    param_data.get('in_graphs', 0)
                ))
                logger.info(f"Параметр ID {param_id} добавлен")
            
            self.connection.commit()
            return param_id
            
        except sqlite3.Error as e:
            logger.error(f"Ошибка добавления параметра: {e}")
            self.connection.rollback()
            raise
    
    def add_parameter_data(self, device_id: int, parameter_id: int, 
                          timestamp: int, value: float) -> None:
        """
        Добавление архивных данных параметра
        
        Args:
            device_id: ID устройства
            parameter_id: ID параметра
            timestamp: временная метка
            value: значение параметра
        """
        try:
            # Проверяем, есть ли уже такая запись
            self.cursor.execute('''
                SELECT id FROM parameter_data 
                WHERE parameter_id = ? AND timestamp = ?
            ''', (parameter_id, timestamp))
            
            existing = self.cursor.fetchone()
            
            if not existing:
                formatted_time = datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S')
                
                self.cursor.execute('''
                    INSERT INTO parameter_data 
                    (parameter_id, device_id, timestamp, value, formatted_time)
                    VALUES (?, ?, ?, ?, ?)
                ''', (parameter_id, device_id, timestamp, value, formatted_time))
                
                logger.debug(f"Данные параметра {parameter_id} добавлены")
            
        except sqlite3.Error as e:
            logger.error(f"Ошибка добавления данных параметра: {e}")
            raise
    
    def add_device_archive_data(self, device_id: int, api_instance, 
                               start_date: Optional[str] = None, 
                               end_date: Optional[str] = None, 
                               step: int = 60) -> Dict[str, Any]:
        """
        Добавление архивных данных для всех параметров устройства с in_graphs = 1
        
        Args:
            device_id: ID устройства
            api_instance: экземпляр OwenCloudAPI для получения данных
            start_date: начальная дата (если None - последние 24 часа)
            end_date: конечная дата (если None - текущее время)
            step: шаг дискретизации в секундах
            
        Returns:
            Dict: статистика добавленных данных
        """
        if not start_date or not end_date:
            from datetime import datetime, timedelta
            now = datetime.now()
            end_date = end_date or now.strftime('%Y-%m-%d %H:%M:%S')
            
            if not start_date:
                start_dt = now - timedelta(days=1)
                start_date = start_dt.strftime('%Y-%m-%d %H:%M:%S')
        
        stats = {
            'device_id': device_id,
            'parameters_processed': 0,
            'parameters_with_data': 0,
            'total_records': 0,
            'start_date': start_date,
            'end_date': end_date,
            'step': step
        }
        
        try:
            # Получаем информацию об устройстве
            device_info = api_instance.get_device_info(device_id)
            if not device_info:
                logger.error(f"Устройство {device_id} не найдено")
                return stats
            
            # Добавляем/обновляем информацию об устройстве
            self.add_device({
                'id': device_info.get('id'),
                'name': device_info.get('name'),
                'identifier': device_info.get('identifier'),
                'type': device_info.get('type'),
                'status': device_info.get('status'),
                'model': device_info.get('model')
            })
            
            # Получаем параметры с in_graphs = 1
            parameters = device_info.get('parameters', [])
            graph_parameters = [p for p in parameters if p.get('in_graphs') == 1]
            
            if not graph_parameters:
                logger.info(f"Устройство {device_id} не имеет параметров с in_graphs=1")
                return stats
            
            # Добавляем информацию о параметрах
            for param in graph_parameters:
                self.add_parameter(device_id, param)
            
            # Получаем ID параметров
            param_ids = [p['id'] for p in graph_parameters]
            param_names = {p['id']: p['name'] for p in graph_parameters}
            
            logger.info(f"Запрос архивных данных для {len(param_ids)} параметров...")
            
            # Получаем данные всех параметров
            raw_data = api_instance.get_parameters_data_batch(
                param_ids, start_date, end_date, step, batch_size=5
            )
            
            if raw_data and 'data' in raw_data:
                stats['parameters_processed'] = len(param_ids)
                
                for param_item in raw_data['data']:
                    param_id = param_item.get('id')
                    values = param_item.get('values', [])
                    
                    if values:
                        stats['parameters_with_data'] += 1
                        
                        for val in values:
                            timestamp = val.get('d')
                            value = val.get('v')
                            
                            if timestamp is not None and value is not None:
                                self.add_parameter_data(device_id, param_id, timestamp, value)
                                stats['total_records'] += 1
                
                self.connection.commit()
                logger.info(f"Добавлено {stats['total_records']} записей для устройства {device_id}")
            
            return stats
            
        except Exception as e:
            logger.error(f"Ошибка добавления архивных данных: {e}")
            self.connection.rollback()
            raise
    
    def add_all_devices_archive_data(self, api_instance, 
                                     start_date: Optional[str] = None,
                                     end_date: Optional[str] = None,
                                     step: int = 60) -> List[Dict[str, Any]]:
        """
        Добавление архивных данных для всех устройств
        
        Args:
            api_instance: экземпляр OwenCloudAPI
            start_date: начальная дата
            end_date: конечная дата
            step: шаг дискретизации
            
        Returns:
            List[Dict]: список статистики по каждому устройству
        """
        all_stats = []
        
        try:
            devices = api_instance.get_devices()
            if not devices:
                logger.warning("Нет устройств для обработки")
                return all_stats
            
            logger.info(f"Начало обработки {len(devices)} устройств")
            
            for device in devices:
                device_id = device.get('id')
                if device_id:
                    logger.info(f"Обработка устройства {device_id}...")
                    stats = self.add_device_archive_data(
                        device_id, api_instance, start_date, end_date, step
                    )
                    all_stats.append(stats)
                    
                    # Небольшая задержка между запросами
                    import time
                    time.sleep(0.5)
            
            logger.info("Обработка всех устройств завершена")
            return all_stats
            
        except Exception as e:
            logger.error(f"Ошибка при обработке всех устройств: {e}")
            return all_stats
    
    def delete_device_data(self, device_id: int) -> bool:
        """
        Удаление всех данных устройства
        
        Args:
            device_id: ID устройства
            
        Returns:
            bool: True если удаление успешно
        """
        try:
            # Данные параметров удалятся каскадно благодаря FOREIGN KEY
            self.cursor.execute("DELETE FROM devices WHERE id = ?", (device_id,))
            self.connection.commit()
            
            logger.info(f"Данные устройства {device_id} удалены")
            return True
            
        except sqlite3.Error as e:
            logger.error(f"Ошибка удаления устройства: {e}")
            self.connection.rollback()
            return False
    
    def delete_parameter_data(self, parameter_id: int) -> bool:
        """
        Удаление всех данных конкретного параметра
        
        Args:
            parameter_id: ID параметра
            
        Returns:
            bool: True если удаление успешно
        """
        try:
            # Сначала удаляем архивные данные
            self.cursor.execute(
                "DELETE FROM parameter_data WHERE parameter_id = ?", 
                (parameter_id,)
            )
            
            # Затем удаляем сам параметр
            self.cursor.execute(
                "DELETE FROM parameters WHERE id = ?", 
                (parameter_id,)
            )
            
            self.connection.commit()
            logger.info(f"Данные параметра {parameter_id} удалены")
            return True
            
        except sqlite3.Error as e:
            logger.error(f"Ошибка удаления параметра: {e}")
            self.connection.rollback()
            return False
    
    def delete_archive_data(self, device_id: Optional[int] = None,
                           parameter_id: Optional[int] = None,
                           older_than_days: Optional[int] = None) -> int:
        """
        Удаление архивных данных с возможностью фильтрации
        
        Args:
            device_id: ID устройства (если None - все устройства)
            parameter_id: ID параметра (если None - все параметры)
            older_than_days: удалить данные старше N дней
            
        Returns:
            int: количество удаленных записей
        """
        try:
            query = "DELETE FROM parameter_data WHERE 1=1"
            params = []
            
            if device_id:
                query += " AND device_id = ?"
                params.append(device_id)
            
            if parameter_id:
                query += " AND parameter_id = ?"
                params.append(parameter_id)
            
            if older_than_days:
                threshold = int((datetime.now() - timedelta(days=older_than_days)).timestamp())
                query += " AND timestamp < ?"
                params.append(threshold)
            
            self.cursor.execute(query, params)
            deleted_count = self.cursor.rowcount
            self.connection.commit()
            
            logger.info(f"Удалено {deleted_count} архивных записей")
            return deleted_count
            
        except sqlite3.Error as e:
            logger.error(f"Ошибка удаления архивных данных: {e}")
            self.connection.rollback()
            return 0
    
    def get_device_archive_data(self, device_id: int, 
                               start_time: Optional[int] = None,
                               end_time: Optional[int] = None,
                               param_ids: Optional[List[int]] = None) -> List[sqlite3.Row]:
        """
        Получение архивных данных устройства
        
        Args:
            device_id: ID устройства
            start_time: начальная временная метка
            end_time: конечная временная метка
            param_ids: список ID параметров (если None - все)
            
        Returns:
            List[sqlite3.Row]: список записей
        """
        try:
            query = """
                SELECT pd.*, p.name as parameter_name, p.unit 
                FROM parameter_data pd
                JOIN parameters p ON pd.parameter_id = p.id
                WHERE pd.device_id = ?
            """
            params = [device_id]
            
            if start_time:
                query += " AND pd.timestamp >= ?"
                params.append(start_time)
            
            if end_time:
                query += " AND pd.timestamp <= ?"
                params.append(end_time)
            
            if param_ids:
                placeholders = ','.join(['?'] * len(param_ids))
                query += f" AND pd.parameter_id IN ({placeholders})"
                params.extend(param_ids)
            
            query += " ORDER BY pd.timestamp ASC"
            
            self.cursor.execute(query, params)
            return self.cursor.fetchall()
            
        except sqlite3.Error as e:
            logger.error(f"Ошибка получения архивных данных: {e}")
            return []
    
    def get_devices_with_parameters(self) -> List[sqlite3.Row]:
        """
        Получение списка устройств с количеством параметров
        
        Returns:
            List[sqlite3.Row]: список устройств с дополнительной информацией
        """
        try:
            self.cursor.execute('''
                SELECT d.*, 
                       COUNT(p.id) as parameters_count,
                       SUM(CASE WHEN p.in_graphs = 1 THEN 1 ELSE 0 END) as graph_parameters_count,
                       MAX(pd.timestamp) as last_data_time
                FROM devices d
                LEFT JOIN parameters p ON d.id = p.device_id
                LEFT JOIN parameter_data pd ON d.id = pd.device_id
                GROUP BY d.id
                ORDER BY d.name
            ''')
            return self.cursor.fetchall()
            
        except sqlite3.Error as e:
            logger.error(f"Ошибка получения списка устройств: {e}")
            return []
    
    def get_parameter_statistics(self, parameter_id: int) -> Dict[str, Any]:
        """
        Получение статистики по параметру
        
        Args:
            parameter_id: ID параметра
            
        Returns:
            Dict: статистика
        """
        try:
            self.cursor.execute('''
                SELECT 
                    COUNT(*) as total_records,
                    MIN(value) as min_value,
                    MAX(value) as max_value,
                    AVG(value) as avg_value,
                    MIN(timestamp) as first_data_time,
                    MAX(timestamp) as last_data_time
                FROM parameter_data
                WHERE parameter_id = ?
            ''', (parameter_id,))
            
            stats = dict(self.cursor.fetchone())
            
            # Добавляем информацию о параметре
            self.cursor.execute('''
                SELECT p.*, d.name as device_name
                FROM parameters p
                JOIN devices d ON p.device_id = d.id
                WHERE p.id = ?
            ''', (parameter_id,))
            
            param_info = dict(self.cursor.fetchone())
            stats.update(param_info)
            
            return stats
            
        except sqlite3.Error as e:
            logger.error(f"Ошибка получения статистики: {e}")
            return {}
    
    def export_to_json(self, device_id: Optional[int] = None, 
                      output_file: str = 'export.json') -> bool:
        """
        Экспорт данных в JSON файл
        
        Args:
            device_id: ID устройства (если None - все)
            output_file: имя выходного файла
            
        Returns:
            bool: True если экспорт успешен
        """
        try:
            export_data = {
                'export_date': datetime.now().isoformat(),
                'devices': []
            }
            
            if device_id:
                devices = [{'id': device_id}]
            else:
                devices = self.cursor.execute("SELECT * FROM devices").fetchall()
            
            for device in devices:
                device_dict = dict(device)
                device_id = device_dict['id']
                
                # Получаем параметры устройства
                self.cursor.execute(
                    "SELECT * FROM parameters WHERE device_id = ?", 
                    (device_id,)
                )
                parameters = [dict(p) for p in self.cursor.fetchall()]
                
                # Получаем данные параметров
                for param in parameters:
                    self.cursor.execute(
                        "SELECT timestamp, value FROM parameter_data WHERE parameter_id = ? ORDER BY timestamp",
                        (param['id'],)
                    )
                    param['data'] = [dict(d) for d in self.cursor.fetchall()]
                
                device_dict['parameters'] = parameters
                export_data['devices'].append(device_dict)
            
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"Данные экспортированы в {output_file}")
            return True
            
        except Exception as e:
            logger.error(f"Ошибка экспорта: {e}")
            return False


# Функции для удобного использования вне класса
def create_database(db_path: str = 'owencloud_data.db') -> OwenCloudDatabase:
    """
    Создание новой базы данных и возврат экземпляра менеджера
    
    Args:
        db_path: путь к файлу базы данных
        
    Returns:
        OwenCloudDatabase: экземпляр менеджера БД
    """
    db = OwenCloudDatabase(db_path)
    db.connect()
    db.create_tables()
    return db


def update_device_data(db: OwenCloudDatabase, api_instance, 
                      device_id: int, days_back: int = 1) -> Dict[str, Any]:
    """
    Удобная функция для обновления данных конкретного устройства
    
    Args:
        db: экземпляр менеджера БД
        api_instance: экземпляр API
        device_id: ID устройства
        days_back: количество дней для загрузки
        
    Returns:
        Dict: статистика
    """
    from datetime import datetime, timedelta
    
    end_date = datetime.now()
    start_date = end_date - timedelta(days=days_back)
    
    return db.add_device_archive_data(
        device_id, 
        api_instance,
        start_date.strftime('%Y-%m-%d %H:%M:%S'),
        end_date.strftime('%Y-%m-%d %H:%M:%S')
    )


def cleanup_old_data(db: OwenCloudDatabase, days_to_keep: int = 30) -> int:
    """
    Очистка старых данных
    
    Args:
        db: экземпляр менеджера БД
        days_to_keep: количество дней для хранения
        
    Returns:
        int: количество удаленных записей
    """
    return db.delete_archive_data(older_than_days=days_to_keep)


# Пример использования
if __name__ == '__main__':
    # Пример использования модуля
    from owencloud_api import api
    
    # Создаем базу данных
    db = create_database('owencloud_test.db')
    
    try:
        # Получаем список устройств из API
        devices = api.get_devices()
        
        if devices:
            # Обновляем данные для первого устройства
            first_device = devices[0]
            device_id = first_device.get('id')
            
            print(f"Обновление данных для устройства {device_id}...")
            stats = update_device_data(db, api, device_id, days_back=1)
            
            print(f"Статистика: {stats}")
            
            # Получаем список устройств с параметрами
            devices_with_params = db.get_devices_with_parameters()
            for device in devices_with_params:
                print(f"Устройство: {device['name']}, "
                      f"Параметров: {device['parameters_count']}, "
                      f"Для графиков: {device['graph_parameters_count']}")
        
    finally:
        db.disconnect()