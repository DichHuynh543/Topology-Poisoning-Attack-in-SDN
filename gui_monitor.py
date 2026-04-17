import pandas as pd
from dash import Dash, dcc, html
from dash.dependencies import Input, Output

app = Dash(__name__)

app.layout = html.Div([
    html.H3("Latency Monitoring"),
    
    html.Div([
        html.H4("Biểu đồ Latency"),
        dcc.Graph(id='latency-graph'),
    ]),
    
    html.Div([
        html.H4("Tổng latency 5 mẫu mới nhất"),
        dcc.Graph(id='sum-graph'),
    ]),

    dcc.Interval(id='interval', interval=6100, n_intervals=0)
])

@app.callback(
    [Output('latency-graph', 'figure'), Output('sum-graph', 'figure')],
    Input('interval', 'n_intervals')
)
def update_graph(n):
    # Đọc dữ liệu từ file CSV
    df = pd.read_csv('/home/hoangle/csvfile/monitor.csv')
    df = df.tail(30)
    df['Timestamp'] = pd.to_datetime(df['Timestamp'])
    
    # Tính tổng 5 mẫu mới nhất
    df['Latency_sum'] = df['Latency s1-s2'].rolling(window=5).sum() + df['Latency s2-s3'].rolling(window=5).sum()

    # Biểu đồ latency gốc
    fig_latency = {
        'data': [
            {
                'x': df['Timestamp'],
                'y': df['Latency s1-s2'],
                'type': 'line',
                'name': 'Latency s1-s2',
                'line': {'color': 'mediumseagreen'}
            },
            {
                'x': df['Timestamp'],
                'y': df['Latency s2-s3'],
                'type': 'line',
                'name': 'Latency s2-s3',
                'line': {'color': 'steelblue'}
            }
        ],
    }

    # Biểu đồ tổng 5 mẫu mới nhất
    if not df['Latency_sum'].isnull().all():
        last_sum = df['Latency_sum'].iloc[-1]
        # màu xanh bình thường, > ngưỡng là bất thường chuyển màu đỏ
        sum_color = 'green' if last_sum <= 20 else 'red' 
        marker_color = ['red' if v > 20 else 'green' for v in df['Latency_sum']]
    else:
        sum_color = 'gray'
        marker_color = 'gray'
    
    fig_sum = {
        'data': [
            {
                'x': df['Timestamp'],
                'y': df['Latency_sum'],
                'type': 'scatter',
                'mode': 'lines+markers',
                'name': 'Tổng latency',
                'line': {'color': sum_color, 'dash': 'solid'},
                'marker': {'color': marker_color, 'size': 8}
            }
        ],
    }

    return fig_latency, fig_sum

if __name__ == '__main__':
    app.run(debug=True)

