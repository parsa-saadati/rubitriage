"""Remove raw inputs and extracted text for completed tickets older than the chosen period."""

import argparse

from . import db


def purge(days):
    if days <= 0:
        raise ValueError("Retention must be positive")
    with db.connection() as cur:
        cur.execute(
            """UPDATE tickets SET description='[حذف شده]',log_text='', image_data=NULL,image_mime=NULL,
            observations='{}', outcome=(outcome - 'root_cause_hypothesis' - 'customer_reply_draft' - 'next_action'
            - 'question' - 'ambassador_reply_fa' - 'internal_ops_handoff' - 'extracted_error_summary') || '{"evidence":[]}'::jsonb, raw_purged_at=now()
            WHERE raw_purged_at IS NULL AND status IN ('Ready','Needs Human Review')
            AND (reporter IS NULL OR workflow='closed') AND updated_at<now()-%s*interval '1 day' RETURNING id""",
            (days,),
        )
        ids = [row["id"] for row in cur.fetchall()]
        if ids:
            cur.execute(
                "UPDATE ticket_messages SET body=%s WHERE ticket_id=ANY(%s::uuid[])",
                ("[حذف شده]", ids),
            )
            cur.execute(
                "UPDATE followup_events SET note=%s WHERE ticket_id=ANY(%s::uuid[])",
                ("[حذف شده]", ids),
            )
        return len(ids)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, required=True)
    print(purge(parser.parse_args().days))
