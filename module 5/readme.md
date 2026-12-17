# Модуль 5. Асинхронность, очереди и событийно-ориентированная архитектура   

## Содержание
1. Теоретическое введение: почему синхронные вызовы не масштабируются
2. Message brokers: RabbitMQ vs Kafka
3. Гарантии доставки: at-most-once, at-least-once, exactly-once
4. Event-Driven Architecture и паттерны: pub/sub, CQRS, event sourcing, outbox
5. Asyncio под нагрузкой: TaskGroup, structured concurrency, отмена и таймауты
6. Celery: фоновые задачи и периодические задания
7. Практика: проверка Kafka и aiokafka
8. Практика: producer и consumer
9. Практика: идемпотентный consumer
10. Практика: мониторинг consumer lag
11. Практика: интеграция в проект (order.created → analytics + notifications)
12. Метрики Locust после добавления очередей
13. Выводы
