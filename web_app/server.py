# web_app/server.py
from flask import Flask, render_template, request, jsonify
import sys
import os

# Correctly add the project's root directory ('new_project') to the Python path
# so the server can find the 'app_agent' module.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app_agent.agent import analyze_email

app = Flask(__name__)

@app.route('/')
def home():
    """Renders the main page with the input form."""
    return render_template('index.html')

@app.route('/analyze', methods=['POST'])
def analyze():
    """Receives email text and returns a JSON analysis report."""
    raw_email = request.json.get('email', '')
    if not raw_email:
        return jsonify({"error": "No email text provided"}), 400
    
    try:
        # Call your existing analysis function
        report = analyze_email(raw_email)
        return jsonify(report)
    except Exception as e:
        # Log the error for debugging and return a generic server error
        app.logger.error(f"An unexpected error occurred during analysis: {e}", exc_info=True)
        return jsonify({"error": "An internal server error occurred during analysis."}), 500

if __name__ == '__main__':
    app.run(debug=True)