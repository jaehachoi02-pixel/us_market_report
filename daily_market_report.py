import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import yfinance as yf
import google.generativeai as genai
from datetime import datetime
import pytz

# 설정할 섹터 및 대표 ETF (또는 종목) 리스트
TICKERS = {
    '지수 (S&P 500)': 'SPY',
    '지수 (나스닥)': 'QQQ',
    '기술주': 'XLK',
    '건설주': 'ITB',
    '바이오주': 'XBI',
    '에너지주': 'XLE'
}

def get_market_data_and_news():
    results = {}
    for name, ticker in TICKERS.items():
        stock = yf.Ticker(ticker)
        # 최근 2일치 데이터를 가져와서 전일 대비 등락률 계산
        hist = stock.history(period="2d")
        
        if len(hist) < 2:
            continue
            
        prev_close = hist['Close'].iloc[0]
        current_close = hist['Close'].iloc[1]
        change_pct = ((current_close - prev_close) / prev_close) * 100
        
        # yfinance를 통해 최신 뉴스 5개 가져오기
        news_items = stock.news[:5]
        news_data = []
        news_titles = []
        for item in news_items:
            title = item.get('title', '')
            link = item.get('link', '')
            if title and link:
                news_data.append({'title': title, 'link': link})
                news_titles.append(title)
                
        results[name] = {
            'ticker': ticker,
            'prev_close': prev_close,
            'current_close': current_close,
            'change_pct': change_pct,
            'news': news_data,
            'news_titles_str': " / ".join(news_titles)
        }
    return results

def analyze_with_gemini(market_data):
    # 환경변수에서 Gemini API 키 가져오기 (GitHub Secrets에 등록될 예정)
    gemini_api_key = os.environ.get("GEMINI_API_KEY")
    if not gemini_api_key:
        print("Gemini API Key가 없습니다. AI 요약을 건너뜁니다.")
        return market_data

    # 구글 Gemini API 설정
    genai.configure(api_key=gemini_api_key)
    # 텍스트 생성용 모델 로드 (최신 권장 모델인 gemini-pro 사용)
    model = genai.GenerativeModel('gemini-pro')

    for name, data in market_data.items():
        change = data['change_pct']
        direction = "상승" if change > 0 else "하락"
        titles = data['news_titles_str']
        
        prompt = f"""
        다음은 오늘 미국 주식 시장의 '{name}' ({data['ticker']}) 관련 최신 뉴스 제목들입니다.
        오늘 이 섹터는 전일 대비 {abs(change):.2f}% {direction}했습니다.
        주어진 뉴스 제목들을 바탕으로 오늘 {name} 섹터의 주요 {direction} 원인을 1~2줄로 아주 간결하게 한국어로 요약해주세요. 
        만약 뉴스 제목에 등락에 대한 명확한 원인이 나와있지 않다면 "특이 뉴스 없음" 정도로 요약해주세요.
        
        뉴스 제목들: {titles}
        """
        
        try:
            response = model.generate_content(prompt)
            data['ai_summary'] = response.text.strip()
        except Exception as e:
            print(f"Gemini API 에러 ({name}):", e)
            data['ai_summary'] = "AI 요약을 불러오는 데 실패했습니다."
            
    return market_data

def send_email(market_data):
    sender_email = "jaehachoi02@gmail.com"
    receiver_email = "jaehachoi02@gmail.com"
    
    # GitHub Secrets에서 Gmail 앱 비밀번호 가져오기
    sender_password = os.environ.get("GMAIL_APP_PASSWORD") 

    if not sender_password:
        print("이메일 앱 비밀번호가 설정되지 않아 메일을 보낼 수 없습니다.")
        return

    # 이메일 제목에 넣을 날짜 (한국 시간 기준)
    kst = pytz.timezone('Asia/Seoul')
    now = datetime.now(kst)
    date_str = now.strftime("%Y년 %m월 %d일")

    msg = MIMEMultipart('alternative')
    msg['Subject'] = f"[미국증시 브리핑] {date_str} 주요 섹터 동향 및 원인 분석"
    msg['From'] = sender_email
    msg['To'] = receiver_email

    # HTML 이메일 본문 작성
    html_content = f"""
    <html>
      <head>
        <style>
          body {{ font-family: 'Malgun Gothic', 'Apple SD Gothic Neo', sans-serif; line-height: 1.6; color: #333; }}
          h2 {{ color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; }}
          .sector-card {{ background: #f9f9f9; border: 1px solid #e1e8ed; border-radius: 8px; padding: 15px; margin-bottom: 20px; }}
          .up {{ color: #e74c3c; font-weight: bold; }}
          .down {{ color: #2980b9; font-weight: bold; }}
          .ticker {{ font-size: 1.2em; font-weight: bold; color: #2c3e50; }}
          .price {{ font-size: 1.1em; margin-bottom: 10px; }}
          .ai-summary {{ background-color: #e8f4f8; padding: 12px; border-left: 4px solid #3498db; margin: 15px 0; font-size: 0.95em; border-radius: 4px; }}
          .news-list {{ margin: 0; padding-left: 20px; font-size: 0.9em; }}
          .news-list li {{ margin-bottom: 5px; }}
          a {{ color: #3498db; text-decoration: none; }}
          a:hover {{ text-decoration: underline; }}
        </style>
      </head>
      <body>
        <h2>📊 {date_str} 미국 증시 주요 섹터 마감 브리핑</h2>
    """

    for name, data in market_data.items():
        change = data['change_pct']
        color_class = "up" if change > 0 else "down"
        arrow = "▲" if change > 0 else "▼"
        
        ai_summary = data.get('ai_summary', 'AI 요약 없음')
        
        news_html = ""
        for news in data['news']:
            news_html += f"<li><a href='{news['link']}' target='_blank'>{news['title']}</a></li>"
            
        html_content += f"""
        <div class="sector-card">
            <span class="ticker">{name} ({data['ticker']})</span>
            <div class="price">
                종가: ${data['current_close']:.2f} 
                <span class="{color_class}">({arrow} {abs(change):.2f}%)</span>
            </div>
            
            <div class="ai-summary">
                <strong>🤖 AI 분석:</strong> {ai_summary}
            </div>
            
            <strong>📰 관련 뉴스 출처</strong>
            <ul class="news-list">
                {news_html}
            </ul>
        </div>
        """

    html_content += """
        <p style="font-size: 0.8em; color: #7f8c8d; margin-top: 30px;">
          * 본 이메일은 GitHub Actions 자동화 봇에 의해 발송되었습니다.<br>
          * 기사 원인은 최신 뉴스 헤드라인을 기반으로 AI가 분석한 것으로, 정확도에 한계가 있을 수 있습니다.
        </p>
      </body>
    </html>
    """

    msg.attach(MIMEText(html_content, 'html'))

    try:
        # Gmail SMTP 서버 연결 및 발송
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(sender_email, sender_password)
        server.send_message(msg)
        server.quit()
        print("✅ 이메일 발송 성공!")
    except Exception as e:
        print("❌ 이메일 발송 실패:", e)

if __name__ == "__main__":
    print("데이터를 수집 중입니다...")
    raw_data = get_market_data_and_news()
    
    print("Gemini AI가 뉴스를 분석하여 등락 원인을 찾고 있습니다...")
    analyzed_data = analyze_with_gemini(raw_data)
    
    print("이메일을 발송합니다...")
    send_email(analyzed_data)
