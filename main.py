from datetime import date, datetime
from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import pymysql
import uvicorn

app = FastAPI()


# 建立 MySQL 資料庫連線
def get_connection():
    return pymysql.connect(
        host="localhost",
        user="root",
        password="1234567",  # 請確認這與你本機的 MySQL 密碼一致
        database="shopping_test",
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )


# 定義新增使用者的資料格式
class UserCreate(BaseModel):
    user_name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    create_time: Optional[date] = None


# 定義參團的資料格式
class GroupJoinCreate(BaseModel):
    group_id: int
    user_id: int
    quantity: int


# 首頁：提示所有可用的網址
@app.get("/")
def index():
    return {
        "message": "shopping_test API 運行中",
        "可用的查詢網址": [
            "http://127.0.0.1:8000/users",
            "http://127.0.0.1:8000/group-buys",
            "http://127.0.0.1:8000/group-members",
            "http://127.0.0.1:8000/payments",
            "http://127.0.0.1:8000/delivers",
            "http://127.0.0.1:8000/orders",
        ],
    }


# 1. 查詢所有使用者 (user 表)
@app.get("/users")
def get_users():
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM `user`")
            return cursor.fetchall()
    finally:
        conn.close()


# 2. 查詢所有團購活動 (group_buy 表)
@app.get("/group-buys")
def get_group_buys():
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            sql = """
                SELECT gb.*, u.user_name AS organizer_name
                FROM `group_buy` AS gb
                JOIN `user` AS u ON gb.organizer_id = u.user_id
                ORDER BY gb.group_id DESC
            """
            cursor.execute(sql)
            return cursor.fetchall()
    finally:
        conn.close()


# 3. 查詢所有參團紀錄 (group_member 表)
@app.get("/group-members")
def get_group_members():
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM `group_member`")
            return cursor.fetchall()
    finally:
        conn.close()


# 4. 查詢所有付款紀錄 (payment 表)
@app.get("/payments")
def get_payments():
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM `payment`")
            return cursor.fetchall()
    finally:
        conn.close()


# 5. 查詢所有取貨紀錄 (deliver 表)
@app.get("/delivers")
def get_delivers():
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM `deliver`")
            return cursor.fetchall()
    finally:
        conn.close()


# 6. 查詢參團、付款與取貨整合明細 (JOIN 多表查詢)
@app.get("/orders")
def get_orders():
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            sql = """
                SELECT
                    u.user_id,
                    u.user_name,
                    gb.group_id,
                    gb.product_name,
                    gm.join_id,
                    gm.quantity,
                    gm.total_price,
                    p.payment_id,
                    p.pay_method,
                    p.paid_time,
                    d.deliver_id,
                    d.deliver_method,
                    d.deliver_status,
                    d.deliver_time
                FROM `group_member` AS gm
                JOIN `user` AS u ON gm.user_id = u.user_id
                JOIN `group_buy` AS gb ON gm.group_id = gb.group_id
                LEFT JOIN `payment` AS p ON gm.join_id = p.join_id
                LEFT JOIN `deliver` AS d ON gm.join_id = d.join_id
            """
            cursor.execute(sql)
            return cursor.fetchall()
    finally:
        conn.close()


# 7. 新增使用者 (POST)
@app.post("/users")
def create_user(user: UserCreate):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            sql = """
                INSERT INTO `user` (`user_name`, `phone`, `email`, `create_time`)
                VALUES (%s, %s, %s, %s)
            """
            join_date = user.create_time or date.today()
            cursor.execute(sql, (user.user_name, user.phone, user.email, join_date))
            conn.commit()
            return {"user_id": cursor.lastrowid, "user_name": user.user_name}
    except pymysql.IntegrityError as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"資料重複或違反限制：{e}")
    finally:
        conn.close()


# 8. 新增參團紀錄 (POST)
@app.post("/group-members")
def join_group_buy(item: GroupJoinCreate):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT price, max_quantity FROM `group_buy` WHERE group_id = %s",
                (item.group_id,),
            )
            group = cursor.fetchone()
            if not group:
                raise HTTPException(status_code=404, detail="找不到該團購活動")

            if item.quantity <= 0 or item.quantity > group["max_quantity"]:
                raise HTTPException(status_code=400, detail="購買數量不合法或超過單次限購")

            total_price = group["price"] * item.quantity
            sql = """
                INSERT INTO `group_member`
                    (`group_id`, `user_id`, `quantity`, `total_price`, `join_time`)
                VALUES (%s, %s, %s, %s, %s)
            """
            cursor.execute(
                sql,
                (item.group_id, item.user_id, item.quantity, total_price, datetime.now()),
            )
            conn.commit()
            return {
                "join_id": cursor.lastrowid,
                "group_id": item.group_id,
                "user_id": item.user_id,
                "quantity": item.quantity,
                "total_price": total_price,
            }
    except HTTPException:
        conn.rollback()
        raise
    except pymysql.IntegrityError as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"外鍵或資料錯誤：{e}")
    finally:
        conn.close()


# 讓檔案可以直接透過播放鍵或 python main.py 啟動
if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
