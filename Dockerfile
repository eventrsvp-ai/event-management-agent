FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /opt/event-agent
RUN groupadd --gid 10001 eventagent && useradd --uid 10001 --gid 10001 --create-home eventagent \
    && install -d -o eventagent -g eventagent -m 0700 /var/lib/event-agent
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY app/ app/
COPY data/demo/organizations.csv data/demo/emails.json data/demo/
COPY .streamlit/config.toml .streamlit/config.toml
COPY docker/local_runtime.py docker/local_runtime.py
USER 10001:10001
ENV DATABASE_PATH=/var/lib/event-agent/event_agent.db API_BASE_URL=http://127.0.0.1:8000
EXPOSE 8501
HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=3 CMD ["python","docker/local_runtime.py","--health"]
ENTRYPOINT ["python","docker/local_runtime.py"]
