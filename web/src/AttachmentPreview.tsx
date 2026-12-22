import { useState } from "react";
import { Expand, X } from "lucide-react";
import { useAnimatedDialog } from "./useAnimatedDialog";

export function AttachmentPreview({ ticketId }: { ticketId: string }) {
  const { open, close, dialogProps } = useAnimatedDialog();
  const src = "/v1/tickets/" + ticketId + "/attachment";
  const [viewing, setViewing] = useState(false);
  const [failed, setFailed] = useState(false);
  return (
    <>
      <button
        type="button"
        className="attachment-thumbnail"
        aria-label="نمایش تصویر اصلی"
        title="نمایش تصویر اصلی"
        aria-haspopup="dialog"
        onClick={() => {
          setFailed(false);
          setViewing(true);
          open();
        }}
      >
        <img loading="lazy" src={src} alt="پیوست گزارش سفیر" />
        <span className="expand-icon" aria-hidden="true">
          <Expand size={14} />
        </span>
      </button>
      <dialog
        {...dialogProps}
        className="photo-viewer"
        aria-label="تصویر پیوست گزارش"
        onClick={(event) => {
          if (event.target !== event.currentTarget) return;
          const box = event.currentTarget.getBoundingClientRect();
          if (
            event.clientX < box.left ||
            event.clientX > box.right ||
            event.clientY < box.top ||
            event.clientY > box.bottom
          )
            close();
        }}
        onClose={() => setViewing(false)}
      >
        <button
          type="button"
          className="photo-close"
          aria-label="بستن تصویر"
          onClick={close}
          autoFocus
        >
          <X size={20} />
        </button>
        <div className="photo-stage">
          {viewing &&
            (failed ? (
              <p role="status">تصویر بارگذاری نشد.</p>
            ) : (
              <img
                src={src}
                alt="تصویر اصلی پیوست گزارش"
                onError={() => setFailed(true)}
              />
            ))}
        </div>
      </dialog>
    </>
  );
}
