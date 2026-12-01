#!/usr/bin/env python3
"""kv-store 协议级功能测试。

覆盖 6 种存储引擎（array / rbtree / btree / hash / dhash / skiplist）的
SET / GET / DELETE / COUNT / EXIST 指令族，逐条校验服务端响应，
同时覆盖重复写入、删除不存在的 key 等异常分支。
"""
import socket
import sys
import time

HOST = "127.0.0.1"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 9999
TIMEOUT = 5.0

RES_OK = "OK\r\n"
RES_ALREADY = "Already have this key!\r\n"
RES_FAIL = "Fail\r\n"
RES_NO_KEY = "No such key!\r\n"
RES_TRUE = "True\r\n"
RES_FALSE = "False\r\n"

ENGINES = [
    # (写前缀, 读前缀, 删前缀, 计数, 存在)
    ("SET", "GET", "DELETE", "COUNT", "EXIST"),
    ("RSET", "RGET", "RDELETE", "RCOUNT", "REXIST"),
    ("BSET", "BGET", "BDELETE", "BCOUNT", "BEXIST"),
    ("HSET", "HGET", "HDELETE", "HCOUNT", "HEXIST"),
    ("DHSET", "DHGET", "DHDELETE", "DHCOUNT", "DHEXIST"),
    ("ZSET", "ZGET", "ZDELETE", "ZCOUNT", "ZEXIST"),
]

failures = []


def connect():
    for _ in range(60):
        try:
            sock = socket.create_connection((HOST, PORT), timeout=TIMEOUT)
            sock.settimeout(TIMEOUT)
            return sock
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("kv-store server did not listen on %s:%d" % (HOST, PORT))


def request(sock, line):
    sock.sendall((line + "\n").encode())
    chunks = []
    while True:
        data = sock.recv(4096)
        if not data:
            raise RuntimeError("connection closed while waiting reply of %r" % line)
        chunks.append(data)
        buf = b"".join(chunks)
        if buf.endswith(b"\r\n"):
            return buf.decode()


def check(case, cmd, actual, expected):
    if actual != expected:
        failures.append("%s: %r -> %r (expected %r)" % (case, cmd, actual, expected))
        print("FAIL %-28s %-24r got %r want %r" % (case, cmd, actual, expected))
    else:
        print("PASS %-28s %r" % (case, cmd))


def run_engine(sock, idx, prefixes):
    set_cmd, get_cmd, del_cmd, cnt_cmd, exist_cmd = prefixes
    case = "engine%d" % idx

    check(case, "%s k1 v1" % set_cmd, request(sock, "%s k1 v1" % set_cmd), RES_OK)
    # 重复写入同一个 key 必须被拒绝
    check(
        case,
        "%s k1 v2" % set_cmd,
        request(sock, "%s k1 v2" % set_cmd),
        RES_ALREADY,
    )
    # 值不会被第二次写入覆盖
    check(case, "%s k1" % get_cmd, request(sock, "%s k1" % get_cmd), "v1\r\n")
    check(case, "%s k1" % exist_cmd, request(sock, "%s k1" % exist_cmd), RES_TRUE)
    check(case, "%s k2" % exist_cmd, request(sock, "%s k2" % exist_cmd), RES_FALSE)

    check(case, cnt_cmd, request(sock, cnt_cmd), "1\r\n")
    check(case, "%s k2 v2" % set_cmd, request(sock, "%s k2 v2" % set_cmd), RES_OK)
    check(case, cnt_cmd, request(sock, cnt_cmd), "2\r\n")

    check(case, "%s k1" % del_cmd, request(sock, "%s k1" % del_cmd), RES_OK)
    check(case, cnt_cmd, request(sock, cnt_cmd), "1\r\n")
    check(case, "%s k1" % get_cmd, request(sock, "%s k1" % get_cmd), RES_NO_KEY)
    check(case, "%s k1" % exist_cmd, request(sock, "%s k1" % exist_cmd), RES_FALSE)
    # 删除不存在的 key
    check(case, "%s k1" % del_cmd, request(sock, "%s k1" % del_cmd), RES_NO_KEY)

    check(case, "%s k2" % del_cmd, request(sock, "%s k2" % del_cmd), RES_OK)
    check(case, cnt_cmd, request(sock, cnt_cmd), "0\r\n")


def main():
    sock = connect()
    try:
        # 非法指令与参数数量错误
        for bad in ("NO_SUCH_CMD", "SET onlykey", "GET", "COUNT arg"):
            check("bad_cmd", bad, request(sock, bad), "Error command!\r\n")

        for idx, prefixes in enumerate(ENGINES, start=1):
            run_engine(sock, idx, prefixes)
    finally:
        sock.close()

    if failures:
        print("\n%d case(s) failed" % len(failures))
        for item in failures:
            print("  - " + item)
        return 1
    print("\nall protocol cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
