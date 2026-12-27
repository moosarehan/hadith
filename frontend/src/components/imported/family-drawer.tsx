"use client";

// Based on "Family Drawer" by Cult UI. See THIRD_PARTY.md for what was changed.
import { X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import type { ReactNode } from "react";
import { Drawer } from "vaul";

import { useReducedMotion } from "@/components/layout/Preferences";

/** A drawer from below with several views. It can be dragged by its handle, so text stays selectable. */
export function FamilyDrawer({
  open,
  onOpenChange,
  returnFocus,
  title,
  closeLabel,
  view,
  toolbar,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Puts the focus back where the drawer was opened from. */
  returnFocus: () => void;
  title: string;
  closeLabel: string;
  /** The name of the view in `children`. A new name fades the views over. */
  view: string;
  toolbar?: ReactNode;
  children: ReactNode;
}) {
  const reducedMotion = useReducedMotion();
  return (
    <Drawer.Root open={open} onOpenChange={onOpenChange} handleOnly repositionInputs={false}>
      <Drawer.Portal>
        <Drawer.Overlay className="fixed inset-0 z-50 bg-scrim" />
        <Drawer.Content
          aria-describedby={undefined}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            returnFocus();
          }}
          className="fixed inset-x-0 bottom-0 z-50 mx-auto flex max-h-[92dvh] w-full max-w-2xl flex-col rounded-t-(--radius-bar) border-t border-rule bg-surface text-text shadow-soft outline-none"
        >
          <Drawer.Handle className="my-3! h-1.5! w-12! bg-control! opacity-100!" />
          <div className="flex items-center justify-between gap-2 px-4">
            <Drawer.Title className="headline text-xl">{title}</Drawer.Title>
            <Drawer.Close aria-label={closeLabel} className="grid size-11 place-items-center rounded-control text-muted hover:bg-sunk hover:text-text">
              <X aria-hidden className="size-5" />
            </Drawer.Close>
          </div>
          {toolbar ? <div className="px-4 pb-3">{toolbar}</div> : null}
          <div data-drawer-scroll className="min-h-0 flex-1 overflow-y-auto overscroll-contain border-t border-rule px-4 pt-4 pb-[max(1.5rem,env(safe-area-inset-bottom))]">
            <AnimatePresence initial={false} mode="wait">
              <motion.div
                key={view}
                initial={reducedMotion ? false : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, transition: { duration: reducedMotion ? 0 : 0.08 } }}
                transition={{ duration: reducedMotion ? 0 : 0.18, ease: [0.2, 0, 0, 1] }}
              >
                {children}
              </motion.div>
            </AnimatePresence>
          </div>
        </Drawer.Content>
      </Drawer.Portal>
    </Drawer.Root>
  );
}
