"use client";

import { useEffect, useRef, type ReactNode, type SyntheticEvent } from "react";

/**
 * A window over the page, made with the browser's own dialog: it holds the focus, Escape closes it
 * and the focus goes back to where it came from.
 */
export function Panel({
  id,
  className,
  label,
  labelledBy,
  role,
  onClose,
  children,
}: {
  id?: string;
  className: string;
  label?: string;
  labelledBy?: string;
  role?: "alertdialog";
  onClose: () => void;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    const origin = document.activeElement;
    if (!element.open) element.showModal();
    return () => {
      element.close();
      if (origin instanceof HTMLElement && origin.isConnected) origin.focus({ preventScroll: true });
    };
  }, []);
  const onCancel = (event: SyntheticEvent) => {
    event.preventDefault();
    onClose();
  };
  return (
    <dialog
      ref={dialog}
      id={id}
      className={className}
      role={role}
      aria-label={label}
      aria-labelledby={labelledBy}
      onCancel={onCancel}
      // Only a press on the backdrop has the dialog itself as its target and lies outside its box.
      onClick={(event) => {
        if (event.target !== event.currentTarget) return;
        const { left, right, top, bottom } = event.currentTarget.getBoundingClientRect();
        if (event.clientX < left || event.clientX > right || event.clientY < top || event.clientY > bottom) onClose();
      }}
    >
      {children}
    </dialog>
  );
}
