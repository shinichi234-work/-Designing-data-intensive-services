# Модуль 8. Kubernetes, Helm и CI/CD

`catalog-service` перенесён из Docker Compose в minikube. PostgreSQL запускается как StatefulSet, каталог — как Deployment с двумя начальными репликами. ClusterIP Service предоставляет стабильный адрес, а Nginx Ingress публикует `/api/catalog`.

```text
Клиент или Locust
        |
        v
Nginx Ingress Controller
        |
        v
shop-catalog Service (ClusterIP)
        |
        +--------------------+
        |                    |
        v                    v
catalog Pod 1          catalog Pod 2
        |                    |
        +---------+----------+
                  |
                  v
        PostgreSQL StatefulSet

HPA --> catalog Deployment --> catalog Pods
```

## Контейнер

Dockerfile использует отдельные builder и runtime этапы. Зависимости и сгенерированные gRPC-модули переносятся в финальный образ. Процесс работает от пользователя с UID `10001`.

## Kubernetes

Созданы Namespace, Secret, ConfigMap, StatefulSet PostgreSQL, Deployment каталога, Service, Ingress, seed Job и HPA. Для каталога настроены CPU и memory requests/limits, startup, readiness и liveness probes, а также RollingUpdate без недоступных реплик.

## Проверка

Заполнить после контрольного запуска:

| Проверка | Результат |
|---|---|
| Готовые реплики до нагрузки | 2 из 2 |
| Endpoints Service | 2 готовых адреса до нагрузки |
| Ответ через Ingress | HTTP 200, получены товары |
| Восстановление после перезапуска кластера | 6 из 6 Pod вернулись в Ready |
| Helm lint | Успешно |
| Helm rollback | Успешно, ревизия 3 вернула конфигурацию ревизии 1 |

## HPA

| Этап | Пользователи Locust | CPU utilization | Реплики |
|---|---:|---:|---:|
| До нагрузки | 0 | Метрики собираются | 2 |
| Разгон | до 100 | Выше цели 60% | 2 → 4 |
| Высокая нагрузка | 100 | Выше цели 60% | 4 → 6 |
| После аварийного перезапуска | 0 | metrics-server восстанавливается | 6 |

Контрольный тест продолжался 60 секунд. Locust сохранил 14 029 запросов, 0 ошибок, 236,81 RPS, p50 240 мс и p95 520 мс. События HPA подтвердили два изменения размера: сначала до четырёх, затем до шести реплик.

После теста Docker Desktop с доступной памятью около 4 ГБ завершил контейнер minikube с кодом 137. После запуска Docker Desktop и `minikube start` PostgreSQL, Deployment и данные восстановились. Это ограничение ресурсов локального стенда, а не HTTP-ошибка приложения. Повторные тесты на этом компьютере следует начинать с 30 пользователей либо выполнять после увеличения лимита памяти Docker Desktop.

## Helm

Helm chart параметризует образ, число реплик, порты, ресурсы, probes, Ingress и HPA. PostgreSQL остаётся внешней зависимостью chart. Образ можно обновить через `--set image.tag=<commit SHA>`.

Release `shop` сначала установили с двумя репликами и HPA. Во второй ревизии HPA отключили, а число реплик изменили на три. `helm rollback shop 1` создал третью ревизию, вернул две реплики и восстановил HPA. После отката обе реплики и оба EndpointSlice-адреса были готовы.

## CI

GitHub Actions запускает модульные проверки структуры, компиляцию Python, рендеринг Kustomize и Helm, затем собирает образ каталога. При push в `main` образ публикуется в GHCR с тегом commit SHA.

## Ограничения

- minikube является одноузловым учебным кластером;
- PostgreSQL не имеет реплики;
- Secret не интегрирован с внешним хранилищем секретов;
- HPA принимает решение только по CPU;
- GitHub Actions не имеет доступа к локальному minikube;
- результаты нагрузки зависят от ресурсов компьютера и настроек Docker Desktop.
