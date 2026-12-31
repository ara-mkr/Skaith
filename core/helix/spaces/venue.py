"""Where a space's orders go: the built-in simulator, or the user's own broker account."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from helix.data.history import is_crypto
from helix.execution.live_gate import LiveTradingLockedError

VenueId = Literal["simulated", "broker_paper", "broker_live"]


class VenueError(RuntimeError):
    """The broker refused or could not be reached. The message is safe to show."""


@dataclass(frozen=True, slots=True)
class OrderState:
    """Broker's view of one order."""

    external_id: str
    status: Literal["working", "filled", "cancelled", "rejected"]
    filled_quantity: float
    average_price: float
    detail: str = ""


@dataclass(frozen=True, slots=True)
class AccountState:
    equity: float
    cash: float
    blocked: bool


class Venue(Protocol):
    """Minimal broker surface the desk needs. There is deliberately no withdrawal method."""

    is_live: bool

    def submit(self, *, client_id: str, symbol: str, side: str, quantity: float) -> OrderState: ...

    def lookup(self, client_id: str) -> OrderState | None: ...

    def cancel(self, external_id: str) -> None: ...

    def positions(self) -> dict[str, float]: ...

    def account(self) -> AccountState: ...


_DONE = {"canceled": "cancelled", "expired": "cancelled", "rejected": "rejected"}


class AlpacaVenue:
    """Alpaca account. Paper endpoint unless a live gate result is supplied."""

    def __init__(
        self,
        api_key: str = "",
        secret_key: str = "",
        *,
        token: str = "",
        live: bool = False,
        gate_open: bool = False,
        client: Any | None = None,
    ) -> None:
        if live and not gate_open:
            raise LiveTradingLockedError("Real-money trading is locked")
        self.is_live = live
        self._keys = (api_key, secret_key)
        self._token = token
        self._client = client

    def _api(self) -> Any:
        if self._client is None:
            from alpaca.trading.client import TradingClient

            paper = not self.is_live
            self._client = (
                TradingClient(oauth_token=self._token, paper=paper)
                if self._token
                else TradingClient(*self._keys, paper=paper)
            )
        return self._client

    def _call(self, fn: Callable[[Any], Any]) -> Any:
        """Run one API call, turning vendor errors into messages that never include keys."""
        from alpaca.common.exceptions import APIError
        from requests import RequestException

        try:
            return fn(self._api())
        except APIError as exc:
            code = getattr(exc, "status_code", None)
            if code in {401, 403}:
                raise VenueError(
                    "The broker rejected the sign-in, the API keys or this order"
                ) from exc
            raise VenueError(f"The broker returned an error ({code or 'unknown'})") from exc
        except RequestException as exc:
            raise VenueError("The broker could not be reached") from exc

    @staticmethod
    def _state(raw: Any) -> OrderState:
        status = str(getattr(raw.status, "value", raw.status)).lower()
        return OrderState(
            external_id=str(raw.id),
            status=(
                "filled" if status == "filled" else _DONE.get(status, "working")  # type: ignore[arg-type]
            ),
            filled_quantity=float(raw.filled_qty or 0.0),
            average_price=float(raw.filled_avg_price or 0.0),
            detail=status,
        )

    def submit(self, *, client_id: str, symbol: str, side: str, quantity: float) -> OrderState:
        """Send a market order. `client_id` makes a repeat of the same order harmless."""
        from alpaca.trading.enums import OrderSide, TimeInForce
        from alpaca.trading.requests import MarketOrderRequest

        if is_crypto(symbol):
            raise VenueError("Only stocks and ETFs can be sent to the broker for now")
        request = MarketOrderRequest(
            symbol=symbol,
            qty=round(quantity, 6),
            side=OrderSide.BUY if side == "buy" else OrderSide.SELL,
            time_in_force=TimeInForce.DAY,
            client_order_id=client_id,
        )
        return self._state(self._call(lambda api: api.submit_order(request)))

    def lookup(self, client_id: str) -> OrderState | None:
        from alpaca.common.exceptions import APIError

        try:
            return self._state(self._api().get_order_by_client_id(client_id))
        except APIError as exc:
            if getattr(exc, "status_code", None) == 404:
                return None
            raise VenueError("The broker could not find out about an order") from exc

    def cancel(self, external_id: str) -> None:
        self._call(lambda api: api.cancel_order_by_id(external_id))

    def positions(self) -> dict[str, float]:
        rows = self._call(lambda api: api.get_all_positions())
        return {str(p.symbol).upper(): float(p.qty) for p in rows}

    def account(self) -> AccountState:
        raw = self._call(lambda api: api.get_account())
        return AccountState(
            equity=float(raw.equity),
            cash=float(raw.cash),
            blocked=bool(raw.trading_blocked or raw.account_blocked),
        )
