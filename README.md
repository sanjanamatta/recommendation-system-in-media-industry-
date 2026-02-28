Multi-Domain Personalized Recommendation System

A comprehensive Django-based recommendation system with ML integration, real-time feature engineering, and cross-domain recommendations.

Features

User Authentication: Separate user and admin roles

Multi-Domain Content: News, Videos, Advertisements

ML-Powered Recommendations: DIN, LSTM-Transformer models

Real-Time Processing: Redis-based feature caching

Analytics Dashboard: Comprehensive metrics and visualization

RESTful APIs: Complete API endpoints for all operations

Tech Stack

Backend: Django 5.0, Python 3.11.9

Database: MySQL

Cache: Redis

ML: PyTorch, TensorFlow, Scikit-learn

Frontend: Bootstrap 5, Chart.js

Installation

Create Virtual Environment

----python -m venv venv




media\_venv\\Scripts\\activate

Install Dependencies

pip install -r requirements.txt

mysql database

create database recommendation\_db;

Run Migrations

python manage.py makemigrations
python manage.py migrate

Create Superuser

python manage.py createsuperuser

Generate Sample Data

python data\_generator.py

Generate Recommendations

python manage.py generate\_recommendations

Train Model

python train.py

Load Model

python manage.py register\_model

Run Server

python manage.py runserver

