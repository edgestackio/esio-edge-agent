FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir bacpypes3==0.0.106
COPY bacnet_device.py .
EXPOSE 47808/udp
CMD ["python", "bacnet_device.py", "--address", "0.0.0.0", "--device-id", "1001"]
