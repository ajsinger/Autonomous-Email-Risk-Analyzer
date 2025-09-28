# app_agent/main.py
import json
from .agent import analyze_email

def main():
    # Hardcoded sample email for testing
    sample = (
        "From: IT Support <it-help@micros0ft.com>\n"
        "Received-SPF: softfail\n"
        "Authentication-Results: dkim=fail dmarc=fail\n\n"
        "Urgent: verify your account in 24 hours.\n"
        "Reset link: http://bit.ly/reset-now\n"
        "Also visit https://micros0ft.com-security-reset.example\n"
        "Or http://203.0.113.42/login\n"
    )
    
    print("Starting analysis on hardcoded sample email...")
    report = analyze_email(sample)
    
    # Print the full report as JSON
    print(json.dumps(report, indent=2))
    print("\nAnalysis complete.")

if __name__ == "__main__":
    main()