# Модуль 8. Kubernetes, Helm и CI

В первой итерации `catalog-service` разворачивается в minikube вместе с PostgreSQL. Kubernetes поддерживает две реплики каталога, Ingress публикует HTTP API, а HPA меняет количество Pod по CPU. Helm chart повторяет конфигурацию каталога. GitHub Actions проверяет ресурсы, собирает образ и публикует его в GHCR с тегом commit SHA.

## 1. Инструменты

Нужны Docker Desktop в режиме Linux containers, `kubectl`, minikube, Helm и Python 3.12.

Проверка:

```powershell
docker version
kubectl version --client
minikube version
helm version
```

Установка недостающих инструментов через WinGet:

```powershell
winget install Kubernetes.minikube
winget install Helm.Helm
```

После установки откройте новое окно PowerShell.

## 2. Запуск minikube

Сначала запустите Docker Desktop и дождитесь состояния Engine running.

```powershell
minikube start --driver=docker --cpus=3 --memory=3072
minikube addons enable ingress
minikube addons enable metrics-server
kubectl get nodes
kubectl get pods -A
kubectl get storageclass
```

Узел должен иметь статус `Ready`. Системные Pod могут переходить в `Running` несколько минут.

## 3. Сборка образа

Из папки `Project_8`:

```powershell
docker build --build-arg SERVICE=catalog -t project8-catalog:dev .
minikube image load project8-catalog:dev
minikube image ls | Select-String project8-catalog
```

## 4. Развёртывание обычными манифестами

```powershell
kubectl apply -f kubernetes/namespace.yaml
kubectl apply -f kubernetes/postgres-secret.yaml
kubectl apply -f kubernetes/postgres.yaml
kubectl rollout status statefulset/postgres -n highload --timeout=180s
kubectl apply -f kubernetes/catalog-config.yaml
kubectl apply -f kubernetes/catalog-deployment.yaml
kubectl apply -f kubernetes/catalog-service.yaml
kubectl apply -f kubernetes/catalog-ingress.yaml
kubectl apply -f kubernetes/catalog-hpa.yaml
kubectl apply -f kubernetes/catalog-seed-job.yaml
kubectl rollout status deployment/catalog -n highload --timeout=180s
kubectl wait --for=condition=complete job/catalog-seed -n highload --timeout=180s
```

Проверка состояния:

```powershell
kubectl get pods,svc,ingress,hpa -n highload
kubectl get endpointslice -n highload -l kubernetes.io/service-name=catalog-service
kubectl top pods -n highload
python verify_module8.py
```

Ожидается две готовые реплики каталога и не менее двух адресов у Service.

## 5. Проверка HTTP через Ingress

В отдельном окне PowerShell:

```powershell
kubectl port-forward -n ingress-nginx service/ingress-nginx-controller 8080:80
```

В основном окне:

```powershell
curl.exe -H "Host: shop.local" http://127.0.0.1:8080/api/catalog/products?limit=2
curl.exe -H "Host: shop.local" http://127.0.0.1:8080/api/catalog/products/1
```

Ingress удаляет префикс `/api/catalog`, поэтому приложение получает пути `/products` и `/products/1`.

## 6. Самовосстановление

```powershell
kubectl get pods -n highload -l app=catalog
kubectl delete pod -n highload -l app=catalog
kubectl get pods -n highload -l app=catalog -w
```

Deployment создаст новые Pod и вернёт желаемое количество реплик.

## 7. HPA и Locust

Оставьте port-forward Ingress запущенным. Установите Locust:

```powershell
python -m pip install locust
```

Наблюдение за HPA:

```powershell
kubectl get hpa -n highload -w
```

Наблюдение за Pod выполняйте во втором окне:

```powershell
kubectl get pods -n highload -l app=shop-catalog -w
```

Нагрузка в другом окне:

```powershell
python -m locust -f locustfile_hpa.py --headless -u 30 -r 5 -t 60s --host http://127.0.0.1:8080
```

Во время теста:

```powershell
kubectl top pods -n highload
kubectl describe hpa catalog-hpa -n highload
```

После остановки нагрузки HPA не уменьшает число реплик мгновенно: действует окно стабилизации.

Начинайте с 30 пользователей. Контрольный прогон со 100 пользователями дал 14 029 запросов без HTTP-ошибок и масштабирование с 2 до 6 реплик, но Docker Desktop с лимитом около 4 ГБ завершился по нехватке памяти. Для более высокой нагрузки сначала увеличьте память Docker Desktop или сокращайте длительность теста.

## 8. Helm

Сначала проверьте chart:

```powershell
helm lint helm/catalog
helm template shop helm/catalog -n highload
```

Чтобы перейти от обычных манифестов к Helm, удалите только ресурсы каталога:

```powershell
kubectl delete deployment/catalog service/catalog-service ingress/shop-ingress hpa/catalog-hpa job/catalog-seed configmap/catalog-config -n highload
helm upgrade --install shop helm/catalog -n highload
kubectl rollout status deployment/shop-catalog -n highload --timeout=180s
helm list -n highload
helm history shop -n highload
```

Обновление параметра:

```powershell
helm upgrade shop helm/catalog -n highload --set autoscaling.enabled=false --set replicaCount=3
kubectl get deployment,pods -n highload
```

Возврат предыдущей ревизии:

```powershell
helm rollback shop 1 -n highload
kubectl rollout status deployment/shop-catalog -n highload
python verify_module8.py --release shop
```

## 9. Диагностика

```powershell
kubectl get all -n highload
kubectl describe pod -n highload POD_NAME
kubectl logs -n highload POD_NAME
kubectl get events -n highload --sort-by=.lastTimestamp
kubectl get pods -n highload --show-labels
kubectl get endpointslice -n highload
kubectl describe ingress -n highload
```

Порядок диагностики: фактическое состояние, подробности объекта, логи, события.

## 10. Остановка

```powershell
helm uninstall shop -n highload
kubectl delete namespace highload
minikube stop
```

Полное удаление учебного кластера и его данных:

```powershell
minikube delete
```

## Ограничения

- PostgreSQL работает в одном экземпляре.
- Учебные реквизиты PostgreSQL находятся в Kubernetes Secret, но Secret не зашифрован внешним хранилищем.
- HPA использует только CPU.
- minikube состоит из одного узла.
- Локальный кластер недоступен GitHub Actions, поэтому workflow публикует образ, но не выполняет деплой в локальный minikube.
