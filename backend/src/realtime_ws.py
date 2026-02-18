"""
KIS WebSocket 실시간 시세 매니저
- 한투 WebSocket 서버에 연결하여 실시간 체결가 수신
- FastAPI WebSocket 클라이언트에게 브로드캐스트
"""
import json
import threading
import asyncio
import websocket

import token_manager

# ── 상수 ──
WS_URL_MOCK = "ws://ops.koreainvestment.com:31000"
WS_URL_REAL = "ws://ops.koreainvestment.com:21000"


class KISRealtimeManager:
    def __init__(self):
        self.ws = None
        self.connected = False
        self.subscribed_codes: set[str] = set()
        self._queues: list[asyncio.Queue] = []
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None

    # ═══════════════════════════════
    #  접속 / 해제
    # ═══════════════════════════════

    def connect(self):
        """KIS WebSocket 연결 (백그라운드 스레드)"""
        if self.connected:
            return

        config = token_manager.load_config()
        is_mock = config.get("Mock", True)
        ws_url = WS_URL_MOCK if is_mock else WS_URL_REAL

        print(f"[WS] KIS WebSocket 연결 시도... ({ws_url})")

        self.ws = websocket.WebSocketApp(
            ws_url,
            on_open=self._on_open,
            on_message=self._on_message,
            on_error=self._on_error,
            on_close=self._on_close,
        )

        self._thread = threading.Thread(
            target=self.ws.run_forever,
            kwargs={"ping_interval": 30},
            daemon=True,
        )
        self._thread.start()

    def set_loop(self, loop: asyncio.AbstractEventLoop):
        self._loop = loop

    # ═══════════════════════════════
    #  구독 관리
    # ═══════════════════════════════

    def subscribe(self, code: str):
        """종목 실시간 체결가 구독"""
        self.subscribed_codes.add(code)
        if self.connected:
            self._send_subscribe(code, tr_type="1")
            print(f"[WS] {code} 구독 시작")

    def unsubscribe(self, code: str):
        """종목 구독 해제"""
        self.subscribed_codes.discard(code)
        if self.connected:
            self._send_subscribe(code, tr_type="2")
            print(f"[WS] {code} 구독 해제")

    def switch_stock(self, new_code: str):
        """종목 전환 (기존 해제 → 신규 구독)"""
        for old in list(self.subscribed_codes):
            self.unsubscribe(old)
        self.subscribe(new_code)

    # ═══════════════════════════════
    #  프론트엔드 큐 관리
    # ═══════════════════════════════

    def create_queue(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        self._queues.append(q)
        return q

    def remove_queue(self, q: asyncio.Queue):
        if q in self._queues:
            self._queues.remove(q)

    # ═══════════════════════════════
    #  내부 콜백
    # ═══════════════════════════════

    def _on_open(self, ws):
        self.connected = True
        print("[WS] KIS WebSocket 연결 성공")
        for code in self.subscribed_codes:
            self._send_subscribe(code, tr_type="1")

    def _on_message(self, ws, message):
        try:
            # JSON 제어 메시지 (구독 응답 등)
            if message.startswith("{") or message.startswith("["):
                ctrl = json.loads(message)
                header = ctrl.get("header", {})
                tr_id = header.get("tr_id", "")
                msg_cd = header.get("msg_cd", "")
                msg1 = ctrl.get("body", {}).get("msg1", "")
                print(f"[WS] 제어: {tr_id} {msg_cd} {msg1}")
                return

            # 실시간 데이터: encrypted|tr_id|count|data
            parts = message.split("|")
            if len(parts) < 4:
                return

            tr_id = parts[1]
            raw_data = parts[3]

            if tr_id == "H0STCNT0":
                fields = raw_data.split("^")
                parsed = self._parse_price(fields)
                if parsed:
                    self._broadcast(parsed)
        except Exception as e:
            print(f"[WS] 메시지 처리 오류: {e}")

    def _on_error(self, ws, error):
        print(f"[WS] 오류: {error}")
        self.connected = False

    def _on_close(self, ws, close_status_code, close_msg):
        print(f"[WS] 연결 종료: {close_status_code}")
        self.connected = False

    # ═══════════════════════════════
    #  파싱 / 전송
    # ═══════════════════════════════

    def _parse_price(self, fields: list[str]) -> dict | None:
        """H0STCNT0 실시간 체결가 파싱"""
        if len(fields) < 14:
            return None
        try:
            return {
                "type": "realtime_price",
                "code": fields[0],                    # 종목코드
                "time": fields[1],                    # 체결시간 HHMMSS
                "price": int(fields[2]),              # 현재가
                "change_sign": fields[3],             # 전일대비부호
                "change": int(fields[4]),             # 전일대비
                "change_rate": float(fields[5]),      # 등락률
                "open": int(fields[7]),               # 시가
                "high": int(fields[8]),               # 고가
                "low": int(fields[9]),                # 저가
                "volume": int(fields[12]),            # 체결수량
                "acc_volume": int(fields[13]),        # 누적거래량
            }
        except (ValueError, IndexError):
            return None

    def _broadcast(self, data: dict):
        """모든 프론트엔드 큐에 데이터 전송"""
        if not self._loop:
            return
        msg = data
        dead: list[asyncio.Queue] = []
        for q in self._queues:
            try:
                self._loop.call_soon_threadsafe(q.put_nowait, msg)
            except asyncio.QueueFull:
                pass  # 큐 풀이면 드롭
            except Exception:
                dead.append(q)
        for q in dead:
            self._queues.remove(q)

    def _send_subscribe(self, code: str, tr_type: str = "1"):
        """구독/해제 메시지 전송"""
        if not self.ws or not self.connected:
            return
        try:
            approval_key = token_manager.get_approval_key()
            msg = {
                "header": {
                    "approval_key": approval_key,
                    "custtype": "P",
                    "tr_type": tr_type,
                    "content-type": "utf-8",
                },
                "body": {
                    "input": {
                        "tr_id": "H0STCNT0",
                        "tr_key": code,
                    }
                },
            }
            self.ws.send(json.dumps(msg))
        except Exception as e:
            print(f"[WS] 구독 전송 오류: {e}")


# ── 싱글톤 ──
realtime_manager = KISRealtimeManager()
