import requests
from rasa_sdk import Action, Tracker
from rasa_sdk.executor import CollectingDispatcher

# ============================================================
# CONFIG — đổi thành customerId thật khi test
# ============================================================
BASE_URL = "http://localhost:5163/api/chatbots"
TEST_CUSTOMER_ID = "61f814d6-f0ae-4b05-b8a9-ed74ffed2180"

STATUS_LABEL = {
    0: "Đã hủy ❌",
    1: "Chờ xác nhận ⏳",
    2: "Đang xử lý 🔄",
    3: "Đang giao hàng 🚚",
    4: "Hoàn thành ✅",
}


def get_customer_id(tracker: Tracker) -> str:
    # ============================================================
    # Ưu tiên lấy từ metadata (dùng khi tích hợp frontend sau này)
    # Fallback về TEST_CUSTOMER_ID khi chạy rasa shell
    # ============================================================
    metadata = tracker.get_slot("session_started_metadata") or {}
    return metadata.get("customer_id", TEST_CUSTOMER_ID)


class ActionCheckPendingOrders(Action):

    def name(self) -> str:
        return "action_check_pending_orders"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: dict) -> list:

        customer_id = get_customer_id(tracker)

        try:
            resp = requests.get(
                f"{BASE_URL}/orders/pending",
                params={"customerId": customer_id},
                timeout=5
            )
        except requests.exceptions.ConnectionError:
            dispatcher.utter_message(
                text="Xin lỗi Quý khách, hiện tại hệ thống không thể kết nối. Vui lòng thử lại sau."
            )
            return []

        if resp.status_code == 404 or (resp.status_code == 200 and len(resp.json()) == 0):
            dispatcher.utter_message(
                text="Quý khách hiện không có đơn hàng nào đang chờ xử lý hoặc đang giao."
            )
            return []

        if resp.status_code != 200:
            dispatcher.utter_message(
                text="Hệ thống gặp sự cố khi truy vấn đơn hàng. Quý khách vui lòng thử lại sau."
            )
            return []

        orders = resp.json()
        lines = [f"Quý khách hiện có **{len(orders)}** đơn hàng chưa hoàn thành:\n"]

        for i, o in enumerate(orders, start=1):
            status_text = STATUS_LABEL.get(o["statusCode"], o["status"])
            order_date  = o["orderDate"][:10]  # lấy YYYY-MM-DD
            lines.append(
                f"{i}. Đơn ngày {order_date} — "
                f"{o['totalAmount']:,.0f}₫ — "
                f"Trạng thái: {status_text} — "
                f"Thanh toán: {o['paymentMethod']}"
            )

        dispatcher.utter_message(text="\n".join(lines))
        return []


class ActionCheckOrderStatus(Action):

    def name(self) -> str:
        return "action_check_order_status"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: dict) -> list:

        customer_id = get_customer_id(tracker)

        try:
            resp = requests.get(
                f"{BASE_URL}/orders/latest-status",
                params={"customerId": customer_id},
                timeout=5
            )
        except requests.exceptions.ConnectionError:
            dispatcher.utter_message(
                text="Xin lỗi Quý khách, hiện tại hệ thống không thể kết nối. Vui lòng thử lại sau."
            )
            return []

        if resp.status_code == 404:
            dispatcher.utter_message(
                text="Quý khách chưa có đơn hàng nào trong hệ thống."
            )
            return []

        if resp.status_code != 200:
            dispatcher.utter_message(
                text="Hệ thống gặp sự cố khi truy vấn đơn hàng. Quý khách vui lòng thử lại sau."
            )
            return []

        o = resp.json()
        status_text = STATUS_LABEL.get(o["statusCode"], o["status"])
        order_date  = o["orderDate"][:10]

        msg = (
            f"Đơn hàng gần nhất của Quý khách:\n"
            f"• Ngày đặt: {order_date}\n"
            f"• Tổng tiền: {o['totalAmount']:,.0f}₫\n"
            f"• Trạng thái: {status_text}\n"
            f"• Thanh toán: {o['paymentMethod']}"
        )

        if o["statusCode"] == 4 and o.get("deliveredDate"):
            msg += f"\n• Ngày giao: {o['deliveredDate'][:10]}"

        dispatcher.utter_message(text=msg)
        return []