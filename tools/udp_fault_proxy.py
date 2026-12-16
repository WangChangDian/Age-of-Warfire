#!/usr/bin/env python3
"""Deterministic local UDP fault proxy for Warfire ENet smoke tests.

The proxy relays one active client flow to a UDP target and schedules packets
with configurable delay, jitter, deterministic drop/duplicate cadence, and
optional seeded random loss/duplication. It is a development/test tool only.
"""
from __future__ import annotations

import argparse
import heapq
import json
import random
import selectors
import signal
import socket
import sys
import time
from dataclasses import dataclass, field


@dataclass
class DirectionStats:
    received: int = 0
    forwarded: int = 0
    dropped: int = 0
    duplicated: int = 0
    delayed: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "received": self.received,
            "forwarded": self.forwarded,
            "dropped": self.dropped,
            "duplicated": self.duplicated,
            "delayed": self.delayed,
        }


@dataclass(order=True)
class ScheduledPacket:
    due: float
    order: int
    direction: str
    session_id: int
    payload: bytes


@dataclass
class Session:
    session_id: int
    client_addr: tuple[str, int]
    sock: socket.socket
    last_seen: float = field(default_factory=time.monotonic)


class FaultProxy:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.listen_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.listen_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listen_sock.bind((args.listen_host, args.listen_port))
        self.listen_sock.setblocking(False)
        self.selector = selectors.DefaultSelector()
        self.selector.register(self.listen_sock, selectors.EVENT_READ, ("listen", 0))
        self.target_addr = (socket.gethostbyname(args.target_host), args.target_port)
        self.sessions: dict[tuple[str, int], Session] = {}
        self.active_session_id = 0
        self.next_session_id = 1
        self.queue: list[ScheduledPacket] = []
        self.order = 0
        self.running = True
        self.stats = {
            "client_to_server": DirectionStats(),
            "server_to_client": DirectionStats(),
        }
        self.direction_counters = {"client_to_server": 0, "server_to_client": 0}
        self.rng = {
            "client_to_server": random.Random(args.seed ^ 0xC1A3),
            "server_to_client": random.Random(args.seed ^ 0x5E2B),
        }
        self.started_at = time.monotonic()
        self.max_queue_depth = 0

    def request_stop(self, _signum: int | None = None, _frame: object | None = None) -> None:
        self.running = False

    def _open_session(self, client_addr: tuple[str, int]) -> Session:
        if self.sessions:
            for old in list(self.sessions.values()):
                self._close_session(old)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setblocking(False)
        sock.connect(self.target_addr)
        session = Session(self.next_session_id, client_addr, sock)
        self.next_session_id += 1
        self.sessions[client_addr] = session
        self.active_session_id = session.session_id
        self.selector.register(sock, selectors.EVENT_READ, ("upstream", session.session_id))
        return session

    def _close_session(self, session: Session) -> None:
        try:
            self.selector.unregister(session.sock)
        except Exception:
            pass
        try:
            session.sock.close()
        except OSError:
            pass
        self.sessions.pop(session.client_addr, None)

    def _session_for(self, client_addr: tuple[str, int]) -> Session:
        session = self.sessions.get(client_addr)
        if session is None or session.session_id != self.active_session_id:
            session = self._open_session(client_addr)
        session.last_seen = time.monotonic()
        return session

    def _schedule(self, direction: str, session_id: int, payload: bytes) -> None:
        stats = self.stats[direction]
        stats.received += 1
        self.direction_counters[direction] += 1
        packet_number = self.direction_counters[direction]
        if self._should_drop(direction, packet_number):
            stats.dropped += 1
            return
        copies = 2 if self._should_duplicate(direction, packet_number) else 1
        if copies > 1:
            stats.duplicated += 1
        for copy_index in range(copies):
            now = time.monotonic()
            delay_ms = float(self.args.delay_ms)
            if self.args.jitter_ms > 0:
                delay_ms += self.rng[direction].uniform(0.0, float(self.args.jitter_ms))
            if copy_index > 0:
                delay_ms += min(2.0, max(0.1, float(self.args.delay_ms) * 0.25))
            self.order += 1
            heapq.heappush(
                self.queue,
                ScheduledPacket(now + delay_ms / 1000.0, self.order, direction, session_id, payload),
            )
            stats.forwarded += 1
            stats.delayed += 1
        self.max_queue_depth = max(self.max_queue_depth, len(self.queue))

    def _should_drop(self, direction: str, packet_number: int) -> bool:
        drop_every = int(self.args.drop_every)
        if drop_every > 0 and packet_number % drop_every == int(self.args.drop_offset):
            return True
        return self.rng[direction].random() * 100.0 < float(self.args.loss_percent)

    def _should_duplicate(self, direction: str, packet_number: int) -> bool:
        duplicate_every = int(self.args.duplicate_every)
        if duplicate_every > 0 and packet_number % duplicate_every == int(self.args.duplicate_offset):
            return True
        return self.rng[direction].random() * 100.0 < float(self.args.duplicate_percent)

    def _deliver_due(self) -> None:
        now = time.monotonic()
        while self.queue and self.queue[0].due <= now:
            packet = heapq.heappop(self.queue)
            if packet.session_id != self.active_session_id:
                continue
            session = self.sessions.get(self._client_addr_for_session(packet.session_id) or ("", 0))
            if session is None:
                continue
            try:
                if packet.direction == "client_to_server":
                    session.sock.send(packet.payload)
                else:
                    self.listen_sock.sendto(packet.payload, session.client_addr)
            except (BlockingIOError, ConnectionRefusedError, OSError):
                # UDP is best-effort; a single failed send must not stop the proxy.
                continue

    def _client_addr_for_session(self, session_id: int) -> tuple[str, int] | None:
        for address, session in self.sessions.items():
            if session.session_id == session_id:
                return address
        return None

    def run(self) -> dict[str, object]:
        while self.running:
            if self.args.duration_seconds > 0 and time.monotonic() - self.started_at >= self.args.duration_seconds:
                break
            self._deliver_due()
            timeout = 0.002
            if self.queue:
                timeout = min(timeout, max(0.0, self.queue[0].due - time.monotonic()))
            events = self.selector.select(timeout)
            for key, _mask in events:
                kind, session_id = key.data
                if kind == "listen":
                    try:
                        payload, client_addr = self.listen_sock.recvfrom(65535)
                    except BlockingIOError:
                        continue
                    session = self._session_for(client_addr)
                    self._schedule("client_to_server", session.session_id, payload)
                else:
                    session = next((s for s in self.sessions.values() if s.session_id == session_id), None)
                    if session is None:
                        continue
                    try:
                        payload = session.sock.recv(65535)
                    except (BlockingIOError, ConnectionRefusedError):
                        continue
                    self._schedule("server_to_client", session.session_id, payload)
        self._deliver_due()
        for session in list(self.sessions.values()):
            self._close_session(session)
        self.selector.close()
        self.listen_sock.close()
        return self._stats_payload()

    def _stats_payload(self) -> dict[str, object]:
        c2s = self.stats["client_to_server"]
        s2c = self.stats["server_to_client"]
        return {
            "listen": [self.args.listen_host, self.args.listen_port],
            "target": [self.target_addr[0], self.target_addr[1]],
            "parameters": {
                "delay_ms": self.args.delay_ms,
                "jitter_ms": self.args.jitter_ms,
                "loss_percent": self.args.loss_percent,
                "duplicate_percent": self.args.duplicate_percent,
                "drop_every": self.args.drop_every,
                "drop_offset": self.args.drop_offset,
                "duplicate_every": self.args.duplicate_every,
                "duplicate_offset": self.args.duplicate_offset,
                "seed": self.args.seed,
            },
            "client_to_server": c2s.as_dict(),
            "server_to_client": s2c.as_dict(),
            "total_received": c2s.received + s2c.received,
            "total_forwarded": c2s.forwarded + s2c.forwarded,
            "total_dropped": c2s.dropped + s2c.dropped,
            "total_duplicated": c2s.duplicated + s2c.duplicated,
            "total_delayed": c2s.delayed + s2c.delayed,
            "max_queue_depth": self.max_queue_depth,
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listen-host", default="127.0.0.1")
    parser.add_argument("--listen-port", type=int, required=True)
    parser.add_argument("--target-host", default="127.0.0.1")
    parser.add_argument("--target-port", type=int, required=True)
    parser.add_argument("--delay-ms", type=int, default=0)
    parser.add_argument("--jitter-ms", type=int, default=0)
    parser.add_argument("--loss-percent", type=float, default=0.0)
    parser.add_argument("--duplicate-percent", type=float, default=0.0)
    parser.add_argument("--drop-every", type=int, default=0)
    parser.add_argument("--drop-offset", type=int, default=0)
    parser.add_argument("--duplicate-every", type=int, default=0)
    parser.add_argument("--duplicate-offset", type=int, default=0)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument("--duration-seconds", type=float, default=0.0)
    parser.add_argument("--stats-file", default="")
    return parser


def validate_args(args: argparse.Namespace) -> None:
    if args.delay_ms < 0 or args.jitter_ms < 0:
        raise SystemExit("delay/jitter must be non-negative")
    if not 0 <= args.loss_percent <= 100 or not 0 <= args.duplicate_percent <= 100:
        raise SystemExit("percent values must be in [0, 100]")
    if args.drop_every < 0 or args.duplicate_every < 0:
        raise SystemExit("cadence values must be non-negative")
    if args.drop_every > 1 and not 0 <= args.drop_offset < args.drop_every:
        raise SystemExit("drop-offset must be in [0, drop-every)")
    if args.duplicate_every > 1 and not 0 <= args.duplicate_offset < args.duplicate_every:
        raise SystemExit("duplicate-offset must be in [0, duplicate-every)")


def main() -> int:
    args = build_parser().parse_args()
    validate_args(args)
    proxy = FaultProxy(args)
    signal.signal(signal.SIGTERM, proxy.request_stop)
    signal.signal(signal.SIGINT, proxy.request_stop)
    print(
        "UDP_PROXY_READY listen=%s:%d target=%s:%d delay_ms=%d jitter_ms=%d "
        "drop_every=%d duplicate_every=%d seed=%d"
        % (
            args.listen_host,
            args.listen_port,
            args.target_host,
            args.target_port,
            args.delay_ms,
            args.jitter_ms,
            args.drop_every,
            args.duplicate_every,
            args.seed,
        ),
        flush=True,
    )
    stats = proxy.run()
    if args.stats_file:
        with open(args.stats_file, "w", encoding="utf-8") as handle:
            json.dump(stats, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
    print("UDP_PROXY_STATS " + json.dumps(stats, ensure_ascii=False, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
