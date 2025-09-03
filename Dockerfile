# Use official Python 3.13 runtime as base
FROM python:3.13-slim

# Set working directory inside container
WORKDIR /app

# Copy requirements first (to leverage Docker cache)
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the project
COPY . .

# Expose Flask port
EXPOSE 5005

# Set environment variables for Flask
ENV FLASK_APP=app.py
ENV FLASK_RUN_HOST=0.0.0.0
ENV FLASK_RUN_PORT=5005
#ENV FLASK_ENV=development
ENV FLASK_ENV=production

# Run the Flask development server (not recommended for heavy production)
CMD ["flask", "run"]
