# Модуль 8. Контейнеризация, оркестрация и CI/CD

## Содержание блокнота
1. Зачем контейнеризация и Kubernetes: рекап Docker, проблемы оркестрации
2. Docker углублённо: образ vs контейнер, слои и кэш, multi-stage, .dockerignore, не-root, HEALTHCHECK
3. Переход от docker-compose к Kubernetes: соответствие понятий
4. Kubernetes: Pod, Deployment, Service, Ingress, ConfigMap/Secret, namespace, HPA
5. minikube: установка, запуск, аддоны, dashboard, image load, docker-env
6. Деплой 3 микросервисов + Nginx Ingress + PostgreSQL + Redis + Kafka в minikube
7. HPA по CPU: metrics-server, манифест HPA, нагрузочный тест Locust, наблюдение за масштабированием
8. Helm: чарты, values.yaml, шаблоны, install/upgrade/rollback
9. CI/CD: GitHub Actions workflow, blue-green и canary деплой
10. Выводы, ограничения, что дальше, контрольные вопросы
