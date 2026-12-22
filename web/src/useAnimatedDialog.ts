import { useCallback, useEffect, useRef, type SyntheticEvent } from "react";

export function useAnimatedDialog() {
  const ref = useRef<HTMLDialogElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const open = useCallback(() => {
    const node = ref.current;
    if (!node || node.open) return;
    delete node.dataset.closing;
    node.showModal();
  }, []);
  function close() {
    const node = ref.current;
    if (!node?.open || node.dataset.closing) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      node.close();
      return;
    }
    node.dataset.closing = "true";
    timer.current = setTimeout(() => node.close(), 210);
  }
  function onCancel(e: SyntheticEvent<HTMLDialogElement>) {
    e.preventDefault();
    close();
  }
  function onAnimationEnd(e: React.AnimationEvent<HTMLDialogElement>) {
    if (e.target === e.currentTarget && e.animationName === "modal-out") {
      clearTimeout(timer.current);
      e.currentTarget.close();
    }
  }
  return { open, close, dialogProps: { ref, onCancel, onAnimationEnd } };
}
