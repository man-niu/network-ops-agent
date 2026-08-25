FROM python:3.11-slim

WORKDIR /app

# 安装系统依赖（OCR 需要）
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1-mesa-glx libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制源码
COPY . .

# 创建数据目录
RUN mkdir -p /app/app/chroma_db /app/app/knowledge_base

EXPOSE 8000

CMD ["python", "-m", "app.main"]
