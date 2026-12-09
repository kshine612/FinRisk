import { useState, type FormEvent } from "react";

import { useAddTransaction, useAssets, useTransactions } from "../../api/hooks";
import type { Side } from "../../api/types";
import { Card, Empty, ErrorNotice, Loading } from "../../components/ui";
import { formatDate, todayIso, trimDecimal } from "../../format";

const DECIMAL = "^[0-9]+(\\.[0-9]+)?$";

export function TransactionsPanel({ portfolioId }: { portfolioId: string }) {
  const assets = useAssets();
  const transactions = useTransactions(portfolioId);
  const add = useAddTransaction(portfolioId);

  const [assetId, setAssetId] = useState("");
  const [side, setSide] = useState<Side>("BUY");
  const [date, setDate] = useState(todayIso());
  const [quantity, setQuantity] = useState("");
  const [price, setPrice] = useState("");
  const [fees, setFees] = useState("0");

  const symbols = new Map(assets.data?.map((a) => [a.id, a]));
  const chosen = symbols.get(assetId);

  function submit(event: FormEvent) {
    event.preventDefault();
    add.mutate(
      { asset_id: assetId, side, trade_date: date, quantity, price, fees: fees || "0" },
      {
        onSuccess: () => {
          setQuantity("");
          setPrice("");
          setFees("0");
        },
      },
    );
  }

  return (
    <>
      <Card title="Record a trade">
        <form className="form-grid" onSubmit={submit}>
          <label>
            Asset
            <select required value={assetId} onChange={(e) => setAssetId(e.target.value)}>
              <option value="">Choose…</option>
              {assets.data?.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.symbol} ({a.currency})
                </option>
              ))}
            </select>
          </label>
          <label>
            Side
            <select value={side} onChange={(e) => setSide(e.target.value as Side)}>
              <option value="BUY">Buy</option>
              <option value="SELL">Sell</option>
            </select>
          </label>
          <label>
            Date
            <input type="date" required max={todayIso()} value={date} onChange={(e) => setDate(e.target.value)} />
          </label>
          <label>
            Quantity
            <input required inputMode="decimal" pattern={DECIMAL} value={quantity} onChange={(e) => setQuantity(e.target.value)} />
          </label>
          <label>
            Price {chosen && <span className="muted small">({chosen.currency})</span>}
            <input required inputMode="decimal" pattern={DECIMAL} value={price} onChange={(e) => setPrice(e.target.value)} />
          </label>
          <label>
            Fees
            <input inputMode="decimal" pattern={DECIMAL} value={fees} onChange={(e) => setFees(e.target.value)} />
          </label>
          <button type="submit" className="button primary" disabled={add.isPending}>
            {add.isPending ? "Saving…" : "Add transaction"}
          </button>
        </form>
        <ErrorNotice error={add.error} />
      </Card>

      <Card title="Ledger">
        <ErrorNotice error={transactions.error} />
        {transactions.isLoading && <Loading />}
        {transactions.data && transactions.data.length === 0 && <Empty>No transactions yet.</Empty>}
        {transactions.data && transactions.data.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Side</th>
                  <th>Asset</th>
                  <th className="num">Quantity</th>
                  <th className="num">Price</th>
                  <th className="num">Fees</th>
                </tr>
              </thead>
              <tbody>
                {transactions.data.map((t) => (
                  <tr key={t.id}>
                    <td>{formatDate(t.trade_date)}</td>
                    <td>{t.side === "BUY" ? "Buy" : "Sell"}</td>
                    <td>{symbols.get(t.asset_id)?.symbol ?? t.asset_id.slice(0, 8)}</td>
                    <td className="num">{trimDecimal(t.quantity)}</td>
                    <td className="num">{trimDecimal(t.price)}</td>
                    <td className="num">{trimDecimal(t.fees)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
