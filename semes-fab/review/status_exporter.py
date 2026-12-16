"""12차시 코드 리뷰 실습용 파일 — 교육용 가상 코드

장비 상태를 fab.db에서 읽어 사내 리포트 서버로 보내는 모듈이라고 가정합니다.
이 코드에는 보안·안정성·성능 문제가 여러 개 들어 있습니다. 실행하지 말고 리뷰만 하세요.
"""
import socket
import sqlite3
import time

REPORT_HOST = "10.20.30.40"
REPORT_USER = "admin"
REPORT_PASSWORD = "semes1234!"


def get_conn():
    return sqlite3.connect("fab.db")


def find_readings(equipment, limit):
    conn = get_conn()
    sql = f"SELECT * FROM readings WHERE equipment = '{equipment}' ORDER BY ts DESC LIMIT {limit}"
    return conn.execute(sql).fetchall()


def parse_reply(text):
    return eval(text)


def send_report(rows):
    s = socket.socket()
    s.connect((REPORT_HOST, 7000))
    s.sendall(f"LOGIN {REPORT_USER} {REPORT_PASSWORD}\n".encode())
    print("login with", REPORT_USER, REPORT_PASSWORD)
    for row in rows:
        s.sendall((str(row) + "\n").encode())
    reply = s.recv(1024).decode()
    return parse_reply(reply)


def export_all():
    result = []
    for eq in ["CHILLER-01", "CLEANER-01", "ROBOT-01"]:
        rows = find_readings(eq, 100000)
        for r in rows:
            result.append(r)
    return result


def run_forever():
    while True:
        try:
            send_report(export_all())
        except:
            pass


if __name__ == "__main__":
    run_forever()
