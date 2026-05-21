# Procfile — Railway / Heroku deployment
#
# Railway: auto-detects this file
# Heroku:  heroku ps:scale web=1 worker=1 beat=1

web:    gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 300 --log-level info server:app
worker: celery -A queues.celery_app worker --loglevel=info --concurrency=2 --queues=high,default,low
beat:   celery -A queues.celery_app beat --loglevel=info
