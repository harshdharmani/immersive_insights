# Use an official Python runtime based on Debian 11 "Bullseye"
FROM python:3.10-slim-bullseye

# Set the working directory in the container
WORKDIR /app

# Prevent Python from writing pyc files to disc and buffer logs
ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1

# Copy the requirements file
COPY requirements.txt .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code
COPY . .

# Expose the port the app runs on
EXPOSE 8080

# Run the application using Gunicorn, a production-ready WSGI server
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "main:app"]

