from flask import Flask, render_template
from flask_socketio import SocketIO
from routes import price_bp
from routes.futures import futures_bp
from routes.prediction import prediction_bp
from routes.sentiment import sentiment_bp
from routes.analytics import analytics_bp
from routes.coins import coins_bp
from routes.realtime import register_handlers

app = Flask(__name__)
app.config['SECRET_KEY'] = 'virtual-currency-secret'

socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading', path='/ws')

app.register_blueprint(price_bp)
app.register_blueprint(futures_bp)
app.register_blueprint(prediction_bp)
app.register_blueprint(sentiment_bp)
app.register_blueprint(analytics_bp)
app.register_blueprint(coins_bp)

register_handlers(socketio)


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/chart')
def chart():
    return render_template('chart.html')

@app.route('/compare')
def compare():
    return render_template('compare.html')

@app.route('/history')
def history():
    return render_template('history.html')

@app.route('/futures')
def futures():
    return render_template('futures.html')

@app.route('/prediction')
def prediction():
    return render_template('prediction.html')

@app.route('/sentiment')
def sentiment():
    return render_template('sentiment.html')

@app.route('/analytics')
def analytics():
    return render_template('analytics.html')

@app.route('/api_doc')
def api_doc():
    return render_template('api_doc.html')


if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)