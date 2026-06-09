from flask import Flask, jsonify, render_template, request
import database as db
import scraper as sc
import threading
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
app = Flask(__name__)
_scraping = False


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/cards')
def get_cards():
    game = request.args.get('game', 'all')
    return jsonify(db.get_cards_with_latest_price(game))


@app.route('/api/cards/<int:card_id>/history')
def get_card_history(card_id):
    return jsonify(db.get_price_history(card_id))


@app.route('/api/prices', methods=['POST'])
def add_price():
    data = request.json or {}
    try:
        db.add_card_price(
            name=data['name'].strip(),
            game=data['game'],
            price=int(str(data['price']).replace(',', '')),
            rarity=data.get('rarity', '').strip(),
            set_name=data.get('set_name', '').strip(),
            source='manual',
        )
        return jsonify({'status': 'ok'})
    except (KeyError, ValueError) as e:
        return jsonify({'error': str(e)}), 400


@app.route('/api/scrape', methods=['POST'])
def trigger_scrape():
    global _scraping
    if _scraping:
        return jsonify({'status': 'already_running'})

    def run():
        global _scraping
        _scraping = True
        try:
            sc.scrape_all()
        finally:
            _scraping = False

    threading.Thread(target=run, daemon=True).start()
    return jsonify({'status': 'started'})


@app.route('/api/scrape/status')
def scrape_status():
    return jsonify({'scraping': _scraping, 'last_updated': db.get_last_updated()})


@app.route('/api/stats')
def get_stats():
    return jsonify(db.get_stats())


if __name__ == '__main__':
    db.init_db()
    db.seed_initial_data()
    print('\n  カード相場トラッカー起動中 → http://localhost:5000\n')
    app.run(debug=False, host='0.0.0.0', port=5000)
