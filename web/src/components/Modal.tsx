import { useEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { IconClose } from "./Icons";

interface ModalProps {
  title: ReactNode;
  sub?: ReactNode;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
  size?: "md" | "lg" | "xl";
  busy?: boolean;
}

export function Modal({ title, sub, onClose, children, footer, size = "md", busy = false }: ModalProps) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, busy]);

  return createPortal(
    <div
      className="modal-backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && !busy) onClose();
      }}
    >
      <div className={`modal modal--${size}`} role="dialog" aria-modal="true">
        <div className="modal__head">
          <div className="modal__headtext">
            <div className="modal__title">{title}</div>
            {sub && <div className="modal__sub">{sub}</div>}
          </div>
          <button className="btn btn--ghost btn--icon" onClick={onClose} disabled={busy} aria-label="关闭">
            <IconClose />
          </button>
        </div>
        <div className="modal__body">{children}</div>
        {footer && <div className="modal__foot">{footer}</div>}
      </div>
    </div>,
    document.body,
  );
}
