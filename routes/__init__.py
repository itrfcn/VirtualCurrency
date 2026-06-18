from flask import Blueprint

price_bp = Blueprint('price', __name__, url_prefix='/api')

from routes import price
from routes import realtime
from routes import hot
from routes import futures
from routes import prediction
from routes import sentiment
from routes import analytics
from routes import coins