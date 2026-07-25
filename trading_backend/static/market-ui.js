const marketBadge = document.createElement("b");
marketBadge.id = "market-mode";
marketBadge.textContent = "MARKET LOADING";
document.querySelector(".status").append(marketBadge);

async function refreshMarketStatus() {
  try {
    const response = await fetch(`/market/status?symbol=${symbol}`);
    const status = await response.json();
    const proxyLabel = status.is_proxy ? ` · PROXY ${status.provider_symbol}` : "";
    marketBadge.textContent = status.mode === "real"
      ? `${status.source.toUpperCase()} · ${status.fresh ? "LIVE/DELAYED" : "STALE"}${proxyLabel}`
      : status.mode === "synthetic_fallback"
        ? "SIMULATED FALLBACK"
        : "SIMULATED DATA";
    marketBadge.className = status.mode === "real" && status.fresh
      ? "market-real"
      : "market-fallback";
    marketBadge.title = [
      `Source: ${status.source}`,
      `Symbol: ${status.provider_symbol || status.symbol}`,
      `Instrument: ${status.instrument || status.symbol}`,
      status.note || "",
      `History: ${status.history_points || "—"} candles`,
      `Last market time: ${status.last_market_timestamp || "—"}`,
    ].join("\n");
  } catch (error) {
    marketBadge.textContent = "MARKET OFFLINE";
    marketBadge.className = "market-fallback";
  }
}

refreshMarketStatus();
setInterval(refreshMarketStatus, 15000);
