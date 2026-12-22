import { Select } from "./Select";
import { useState } from "react";
import { Alert, api, date, followupLabels } from "./shared";
import type { FollowupState, Ticket } from "./shared";

export function Followup({
  ticket,
  onSaved,
}: {
  ticket: Ticket;
  onSaved: () => void;
}) {
  const [state, setState] = useState<FollowupState>(ticket.followup_state);
  const [note, setNote] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/v1/tickets/" + ticket.id + "/followups", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          state,
          note,
          last_event: ticket.followups.at(-1)?.id || 0,
        }),
      });
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="card section">
      <div className="section-head">
        <h2>پیگیری پرونده</h2>
        <strong>{followupLabels[ticket.followup_state]}</strong>
      </div>
      {ticket.followups.map((f) => (
        <div key={f.id} className="quoted">
          <small>
            {date(f.at)} · {followupLabels[f.state]}
          </small>
          <p>{f.note}</p>
        </div>
      ))}
      <form className="follow" onSubmit={save}>
        <Select
          label="وضعیت پیگیری"
          options={followupLabels}
          value={state}
          onChange={(value) => setState(value as FollowupState)}
        />
        <label>
          یادداشت پیگیری
          <input
            maxLength={600}
            required
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="نتیجهٔ تماس، تحویل برای تعمیر یا تأیید سفیر"
          />
        </label>
        <button disabled={busy || !note.trim()}>ذخیرهٔ پیگیری</button>
      </form>
      <Alert text={error} />
    </section>
  );
}
