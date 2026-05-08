"""
Модуль для работы с SQLite базой данных устройств Owen Cloud
Использует SQLAlchemy ORM
HW24
"""
import os
import json
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any
import logging

from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Index, func
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship, Session
from sqlalchemy import and_, or_, desc, asc

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Создание базового класса для моделей
Base = declarative_base()


# ============================================================
# Модели данных SQLAlchemy
# ============================================================

class Device(Base):
    """Модель устройства"""
    __tablename__ = 'devices'

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    identifier = Column(String, nullable=True)
    type = Column(String, nullable=True)
    status = Column(String, nullable=True)
    model = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Связи
    parameters = relationship("Parameter", back_populates="device", cascade="all, delete-orphan")
    parameter_data = relationship("ParameterData", back_populates="device", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Device(id={self.id}, name='{self.name}')>"

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'identifier': self.identifier,
            'type': self.type,
            'status': self.status,
            'model': self.model,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class Parameter(Base):
    """Модель параметра устройства"""
    __tablename__ = 'parameters'

    id = Column(Integer, primary_key=True)
    device_id = Column(Integer, ForeignKey('devices.id', ondelete='CASCADE'), nullable=False)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    code = Column(String, nullable=True)
    unit = Column(String, nullable=True)
    type = Column(String, nullable=True)
    address = Column(String, nullable=True)
    access = Column(String, nullable=True)
    in_graphs = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Связи
    device = relationship("Device", back_populates="parameters")
    data = relationship("ParameterData", back_populates="parameter", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Parameter(id={self.id}, name='{self.name}', device_id={self.device_id})>"

    def to_dict(self):
        return {
            'id': self.id,
            'device_id': self.device_id,
            'name': self.name,
            'description': self.description,
            'code': self.code,
            'unit': self.unit,
            'type': self.type,
            'address': self.address,
            'access': self.access,
            'in_graphs': self.in_graphs,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class ParameterData(Base):
    """Модель архивных данных параметра"""
    __tablename__ = 'parameter_data'

    id = Column(Integer, primary_key=True, autoincrement=True)
    parameter_id = Column(Integer, ForeignKey('parameters.id', ondelete='CASCADE'), nullable=False)
    device_id = Column(Integer, ForeignKey('devices.id', ondelete='CASCADE'), nullable=False)
    timestamp = Column(Integer, nullable=False)
    value = Column(Float, nullable=True)
    formatted_time = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    # Связи
    parameter = relationship("Parameter", back_populates="data")
    device = relationship("Device", back_populates="parameter_data")

    def __repr__(self):
        return f"<ParameterData(parameter_id={self.parameter_id}, timestamp={self.timestamp}, value={self.value})>"

    def to_dict(self):
        return {
            'id': self.id,
            'parameter_id': self.parameter_id,
            'device_id': self.device_id,
            'timestamp': self.timestamp,
            'value': self.value,
            'formatted_time': self.formatted_time,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


# Создание индексов
# Индексы определяются после объявления классов
Index('idx_parameter_data_parameter_id', ParameterData.parameter_id)
Index('idx_parameter_data_device_id', ParameterData.device_id)
Index('idx_parameter_data_timestamp', ParameterData.timestamp)
Index('idx_parameters_device_id', Parameter.device_id)
Index('idx_parameters_in_graphs', Parameter.in_graphs)


# ============================================================
# Основной класс для работы с БД (совместимый со старым интерфейсом)
# ============================================================

class OwenCloudDatabase:
    """
    Класс для управления базой данных SQLite для хранения данных устройств Owen Cloud
    Использует SQLAlchemy ORM
    """

    def __init__(self, db_path: str = 'owencloud_data.db'):
        """
        Инициализация подключения к базе данных

        Args:
            db_path: путь к файлу базы данных SQLite
        """
        self.db_path = db_path
        self.engine = None
        self.Session = None
        self.session = None

    def connect(self) -> None:
        """Установка соединения с базой данных"""
        try:
            self.engine = create_engine(f'sqlite:///{self.db_path}', echo=False)
            self.Session = sessionmaker(bind=self.engine)
            self.session = self.Session()
            logger.info(f"Подключение к БД {self.db_path} установлено (SQLAlchemy)")
        except Exception as e:
            logger.error(f"Ошибка подключения к БД: {e}")
            raise

    def disconnect(self) -> None:
        """Закрытие соединения с базой данных"""
        if self.session:
            self.session.close()
            logger.info("Соединение с БД закрыто")

    def create_tables(self) -> None:
        """
        Создание всех необходимых таблиц в базе данных
        """
        if not self.engine:
            self.connect()

        try:
            Base.metadata.create_all(self.engine)
            logger.info("Таблицы успешно созданы (SQLAlchemy)")
        except Exception as e:
            logger.error(f"Ошибка создания таблиц: {e}")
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
            device_id = device_data.get('id')

            # Проверяем существование устройства
            device = self.session.query(Device).filter(Device.id == device_id).first()

            if device:
                # Обновляем существующее устройство
                device.name = device_data.get('name', '')
                device.identifier = device_data.get('identifier', '')
                device.type = device_data.get('type', '')
                device.status = device_data.get('status', '')
                device.model = device_data.get('model', '')
                device.updated_at = datetime.now()
                logger.info(f"Устройство ID {device_id} обновлено")
            else:
                # Добавляем новое устройство
                device = Device(
                    id=device_id,
                    name=device_data.get('name', ''),
                    identifier=device_data.get('identifier', ''),
                    type=device_data.get('type', ''),
                    status=device_data.get('status', ''),
                    model=device_data.get('model', '')
                )
                self.session.add(device)
                logger.info(f"Устройство ID {device_id} добавлено")

            self.session.commit()
            return device_id

        except Exception as e:
            logger.error(f"Ошибка добавления устройства: {e}")
            self.session.rollback()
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
            parameter = self.session.query(Parameter).filter(Parameter.id == param_id).first()

            if parameter:
                # Обновляем существующий параметр
                parameter.name = param_data.get('name', '')
                parameter.description = param_data.get('description', '')
                parameter.code = param_data.get('code', '')
                parameter.unit = param_data.get('unit', '')
                parameter.type = param_data.get('type', '')
                parameter.address = param_data.get('address', '')
                parameter.access = param_data.get('access', '')
                parameter.in_graphs = param_data.get('in_graphs', 0)
                parameter.updated_at = datetime.now()
                logger.info(f"Параметр ID {param_id} обновлен")
            else:
                # Добавляем новый параметр
                parameter = Parameter(
                    id=param_id,
                    device_id=device_id,
                    name=param_data.get('name', ''),
                    description=param_data.get('description', ''),
                    code=param_data.get('code', ''),
                    unit=param_data.get('unit', ''),
                    type=param_data.get('type', ''),
                    address=param_data.get('address', ''),
                    access=param_data.get('access', ''),
                    in_graphs=param_data.get('in_graphs', 0)
                )
                self.session.add(parameter)
                logger.info(f"Параметр ID {param_id} добавлен")

            self.session.commit()
            return param_id

        except Exception as e:
            logger.error(f"Ошибка добавления параметра: {e}")
            self.session.rollback()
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
            existing = self.session.query(ParameterData).filter(
                and_(
                    ParameterData.parameter_id == parameter_id,
                    ParameterData.timestamp == timestamp
                )
            ).first()

            if not existing:
                formatted_time = datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S')

                data = ParameterData(
                    parameter_id=parameter_id,
                    device_id=device_id,
                    timestamp=timestamp,
                    value=value,
                    formatted_time=formatted_time
                )
                self.session.add(data)
                logger.debug(f"Данные параметра {parameter_id} добавлены")
                self.session.commit()
            else:
                logger.debug(f"Данные параметра {parameter_id} для timestamp {timestamp} уже существуют")

        except Exception as e:
            logger.error(f"Ошибка добавления данных параметра: {e}")
            self.session.rollback()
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

                self.session.commit()
                logger.info(f"Добавлено {stats['total_records']} записей для устройства {device_id}")

            return stats

        except Exception as e:
            logger.error(f"Ошибка добавления архивных данных: {e}")
            self.session.rollback()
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
            device = self.session.query(Device).filter(Device.id == device_id).first()
            if device:
                self.session.delete(device)
                self.session.commit()
                logger.info(f"Данные устройства {device_id} удалены")
                return True
            else:
                logger.warning(f"Устройство {device_id} не найдено")
                return False

        except Exception as e:
            logger.error(f"Ошибка удаления устройства: {e}")
            self.session.rollback()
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
            parameter = self.session.query(Parameter).filter(Parameter.id == parameter_id).first()
            if parameter:
                self.session.delete(parameter)
                self.session.commit()
                logger.info(f"Данные параметра {parameter_id} удалены")
                return True
            else:
                logger.warning(f"Параметр {parameter_id} не найден")
                return False

        except Exception as e:
            logger.error(f"Ошибка удаления параметра: {e}")
            self.session.rollback()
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
            query = self.session.query(ParameterData)

            if device_id:
                query = query.filter(ParameterData.device_id == device_id)

            if parameter_id:
                query = query.filter(ParameterData.parameter_id == parameter_id)

            if older_than_days:
                threshold = int((datetime.now() - timedelta(days=older_than_days)).timestamp())
                query = query.filter(ParameterData.timestamp < threshold)

            deleted_count = query.delete(synchronize_session=False)
            self.session.commit()

            logger.info(f"Удалено {deleted_count} архивных записей")
            return deleted_count

        except Exception as e:
            logger.error(f"Ошибка удаления архивных данных: {e}")
            self.session.rollback()
            return 0

    def get_device_archive_data(self, device_id: int,
                               start_time: Optional[int] = None,
                               end_time: Optional[int] = None,
                               param_ids: Optional[List[int]] = None) -> List[ParameterData]:
        """
        Получение архивных данных устройства

        Args:
            device_id: ID устройства
            start_time: начальная временная метка
            end_time: конечная временная метка
            param_ids: список ID параметров (если None - все)

        Returns:
            List[ParameterData]: список записей
        """
        try:
            query = self.session.query(ParameterData).filter(ParameterData.device_id == device_id)

            if start_time:
                query = query.filter(ParameterData.timestamp >= start_time)

            if end_time:
                query = query.filter(ParameterData.timestamp <= end_time)

            if param_ids:
                query = query.filter(ParameterData.parameter_id.in_(param_ids))

            query = query.order_by(ParameterData.timestamp.asc())
            return query.all()

        except Exception as e:
            logger.error(f"Ошибка получения архивных данных: {e}")
            return []

    def get_device_archive_data_with_joins(self, device_id: int,
                                           start_time: Optional[int] = None,
                                           end_time: Optional[int] = None) -> List:
        """
        Получение архивных данных устройства с информацией о параметрах (JOIN)

        Args:
            device_id: ID устройства
            start_time: начальная временная метка
            end_time: конечная временная метка

        Returns:
            List: список записей с объединенными данными
        """
        try:
            query = self.session.query(
                ParameterData,
                Parameter.name.label('parameter_name'),
                Parameter.unit.label('unit')
            ).join(Parameter, ParameterData.parameter_id == Parameter.id)

            query = query.filter(ParameterData.device_id == device_id)

            if start_time:
                query = query.filter(ParameterData.timestamp >= start_time)

            if end_time:
                query = query.filter(ParameterData.timestamp <= end_time)

            query = query.order_by(ParameterData.timestamp.asc())
            return query.all()

        except Exception as e:
            logger.error(f"Ошибка получения архивных данных с JOIN: {e}")
            return []

    def get_devices_with_parameters(self) -> List[Device]:
        """
        Получение списка устройств с количеством параметров

        Returns:
            List[Device]: список устройств
        """
        try:
            devices = self.session.query(Device).all()
            return devices

        except Exception as e:
            logger.error(f"Ошибка получения списка устройств: {e}")
            return []

    def get_devices_with_stats(self) -> List[Dict]:
        """
        Получение списка устройств со статистикой (количество параметров, последние данные)

        Returns:
            List[Dict]: список устройств с дополнительной информацией
        """
        try:
            result = self.session.query(
                Device,
                func.count(Parameter.id).label('parameters_count'),
                func.sum(func.cast(Parameter.in_graphs, Integer)).label('graph_parameters_count'),
                func.max(ParameterData.timestamp).label('last_data_time')
            ).outerjoin(Parameter, Device.id == Parameter.device_id)\
             .outerjoin(ParameterData, Device.id == ParameterData.device_id)\
             .group_by(Device.id)\
             .order_by(Device.name).all()

            devices_stats = []
            for device, params_count, graph_count, last_time in result:
                device_dict = device.to_dict()
                device_dict['parameters_count'] = params_count or 0
                device_dict['graph_parameters_count'] = graph_count or 0
                device_dict['last_data_time'] = last_time
                devices_stats.append(device_dict)

            return devices_stats

        except Exception as e:
            logger.error(f"Ошибка получения списка устройств со статистикой: {e}")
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
            # Статистика по данным
            stats = self.session.query(
                func.count(ParameterData.id).label('total_records'),
                func.min(ParameterData.value).label('min_value'),
                func.max(ParameterData.value).label('max_value'),
                func.avg(ParameterData.value).label('avg_value'),
                func.min(ParameterData.timestamp).label('first_data_time'),
                func.max(ParameterData.timestamp).label('last_data_time')
            ).filter(ParameterData.parameter_id == parameter_id).first()

            result = {
                'total_records': stats[0] or 0,
                'min_value': stats[1],
                'max_value': stats[2],
                'avg_value': float(stats[3]) if stats[3] else None,
                'first_data_time': stats[4],
                'last_data_time': stats[5]
            }

            # Информация о параметре
            param = self.session.query(Parameter).filter(Parameter.id == parameter_id).first()
            if param:
                result.update(param.to_dict())
                device = self.session.query(Device).filter(Device.id == param.device_id).first()
                if device:
                    result['device_name'] = device.name

            return result

        except Exception as e:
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

            query = self.session.query(Device)
            if device_id:
                query = query.filter(Device.id == device_id)

            devices = query.all()

            for device in devices:
                device_dict = device.to_dict()

                # Получаем параметры устройства
                parameters = self.session.query(Parameter).filter(Parameter.device_id == device.id).all()

                # Получаем данные параметров
                for param in parameters:
                    param_dict = param.to_dict()
                    data = self.session.query(ParameterData).filter(
                        ParameterData.parameter_id == param.id
                    ).order_by(ParameterData.timestamp).all()
                    param_dict['data'] = [d.to_dict() for d in data]
                    device_dict.setdefault('parameters', []).append(param_dict)

                export_data['devices'].append(device_dict)

            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, ensure_ascii=False, indent=2)

            logger.info(f"Данные экспортированы в {output_file}")
            return True

        except Exception as e:
            logger.error(f"Ошибка экспорта: {e}")
            return False

    # ============================================================
    # Дополнительные методы для тестирования и демонстрации
    # ============================================================

    def add_test_data(self) -> None:
        """
        Добавление тестовых данных для демонстрации работы ORM
        """
        # Создаем тестовое устройство
        test_device = Device(
            id=999,
            name='Тестовое устройство',
            identifier='TEST_001',
            type='test',
            status='active',
            model='TestModel'
        )
        self.session.add(test_device)
        self.session.flush()

        # Создаем тестовые параметры
        test_params = [
            Parameter(id=1001, device_id=999, name='Температура', unit='°C', in_graphs=True),
            Parameter(id=1002, device_id=999, name='Давление', unit='кПа', in_graphs=True),
            Parameter(id=1003, device_id=999, name='Влажность', unit='%', in_graphs=False),
        ]

        for param in test_params:
            self.session.add(param)
        self.session.flush()

        # Создаем тестовые данные
        now = int(datetime.now().timestamp())
        for i in range(10):
            timestamp = now - i * 3600  # каждый час
            self.add_parameter_data(999, 1001, timestamp, 20 + i)
            self.add_parameter_data(999, 1002, timestamp, 101.3 + i * 0.1)

        self.session.commit()
        logger.info("Тестовые данные добавлены")

    def print_test_data(self) -> None:
        """
        Вывод тестовых данных в терминал для демонстрации
        """
        print("\n" + "="*60)
        print("ДЕМОНСТРАЦИЯ РАБОТЫ SQLAlchemy ORM")
        print("="*60)

        # Вывод всех устройств
        devices = self.get_devices_with_stats()
        print("\n--- Устройства ---")
        for device in devices:
            print(f"ID: {device['id']}, Название: {device['name']}, "
                  f"Параметров: {device['parameters_count']}, "
                  f"Для графиков: {device['graph_parameters_count']}")

        # Вывод параметров и их данных
        parameters = self.session.query(Parameter).all()
        print("\n--- Параметры ---")
        for param in parameters:
            stats = self.get_parameter_statistics(param.id)
            print(f"Параметр: {param.name} (ID: {param.id})")
            print(f"  Единица: {param.unit}, В графиках: {param.in_graphs}")
            print(f"  Записей: {stats['total_records']}, "
                  f"Мин: {stats['min_value']}, "
                  f"Макс: {stats['max_value']}, "
                  f"Сред: {stats['avg_value']:.2f}" if stats['avg_value'] else "")

        # Вывод последних данных
        print("\n--- Последние 5 записей данных ---")
        recent_data = self.session.query(ParameterData).order_by(
            desc(ParameterData.timestamp)
        ).limit(5).all()

        for data in recent_data:
            param = self.session.query(Parameter).filter(Parameter.id == data.parameter_id).first()
            param_name = param.name if param else "Unknown"
            print(f"  {data.formatted_time} - {param_name}: {data.value}")


# ============================================================
# Функции для удобного использования вне класса
# ============================================================

def create_database(db_path: str = 'owencloud_data.db') -> OwenCloudDatabase:
    """
    Создание новой базы данных и возврат экземпля менеджера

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


def demonstrate_orm():
    """
    Демонстрация работы ORM без внешнего API
    """
    print("\n" + "="*60)
    print("ДЕМОНСТРАЦИЯ SQLAlchemy ORM С ТЕСТОВЫМИ ДАННЫМИ")
    print("="*60)

    # Создаем базу данных
    db = create_database('test_orm.db')

    try:
        # Добавляем тестовые данные
        db.add_test_data()

        # Выводим данные
        db.print_test_data()

        # Примеры различных запросов через ORM

        print("\n--- Примеры запросов через SQLAlchemy ORM ---")

        # 1. Простая выборка всех устройств
        print("\n1. Все устройства:")
        devices = db.session.query(Device).all()
        for device in devices:
            print(f"   {device}")

        # 2. Выборка с условием
        print("\n2. Устройства с именем, содержащим 'Тест':")
        test_devices = db.session.query(Device).filter(Device.name.like('%Тест%')).all()
        for device in test_devices:
            print(f"   {device}")

        # 3. Выборка параметров с фильтром по флагу in_graphs
        print("\n3. Параметры, отображаемые в графиках:")
        graph_params = db.session.query(Parameter).filter(Parameter.in_graphs == True).all()
        for param in graph_params:
            print(f"   {param}")

        # 4. Выборка с JOIN
        print("\n4. Данные параметров с информацией об устройстве:")
        results = db.session.query(
            ParameterData, Parameter.name, Device.name
        ).join(
            Parameter, ParameterData.parameter_id == Parameter.id
        ).join(
            Device, ParameterData.device_id == Device.id
        ).limit(3).all()

        for data, param_name, device_name in results:
            print(f"   Устройство: {device_name}, Параметр: {param_name}, "
                  f"Значение: {data.value}, Время: {data.formatted_time}")

        # 5. Агрегатные функции
        print("\n5. Статистика по параметрам:")
        param_stats = db.session.query(
            Parameter.name,
            func.count(ParameterData.id).label('count'),
            func.avg(ParameterData.value).label('avg_value')
        ).join(
            ParameterData, Parameter.id == ParameterData.parameter_id
        ).group_by(Parameter.id).all()

        for param_name, count, avg_value in param_stats:
            print(f"   {param_name}: записей={count}, среднее={avg_value:.2f}" if avg_value else f"   {param_name}: записей={count}")

    finally:
        db.disconnect()


# ============================================================
# Пример использования
# ============================================================

if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Работа с БД Owen Cloud (SQLAlchemy ORM)')
    parser.add_argument('--demo', action='store_true', help='Запустить демонстрацию с тестовыми данными')
    parser.add_argument('--test', action='store_true', help='Запустить тесты ORM')

    args = parser.parse_args()

    if args.demo or args.test:
        demonstrate_orm()
    else:
        # Пример использования с реальным API (закомментирован)
        print("Использование:")
        print("  python owencloud_db.py --demo  # Запуск демонстрации с тестовыми данными")
        print("  python owencloud_db.py --test  # Запуск тестов ORM")
        print()
        print("Для работы с реальным API раскомментируйте код ниже и подключите owencloud_api")

        # from owencloud_api import api
        #
        # # Создаем базу данных
        # db = create_database('owencloud_data.db')
        #
        # try:
        #     # Получаем список устройств из API
        #     devices = api.get_devices()
        #
        #     if devices:
        #         # Обновляем данные для первого устройства
        #         first_device = devices[0]
        #         device_id = first_device.get('id')
        #
        #         print(f"Обновление данных для устройства {device_id}...")
        #         stats = update_device_data(db, api, device_id, days_back=1)
        #
        #         print(f"Статистика: {stats}")
        #
        #         # Получаем список устройств с параметрами
        #         devices_with_stats = db.get_devices_with_stats()
        #         for device in devices_with_stats:
        #             print(f"Устройство: {device['name']}, "
        #                   f"Параметров: {device['parameters_count']}, "
        #                   f"Для графиков: {device['graph_parameters_count']}")
        #
        # finally:
        #     db.disconnect()