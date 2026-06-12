import ssl
import websockets

ssl_context = ssl.SSLContext()
ssl_context.verify_mode = ssl.CERT_NONE

async with websockets.connect('wss://16.16.66.137', ssl=ssl_context) as websocket:
    print("YOLOOOO")
