import type { ReactNode } from "react";

import { Marble } from "@/components/paper/Marble";
import { BOOKS } from "@/scene/papers";

/** The open book as a flat page: a ruled leaf and the marbled lining beside it. No 3D code. */
export function Spread({ children, label }: { children: ReactNode; label?: ReactNode }) {
  return (
    <main id="content" tabIndex={-1} className="stone">
      <div className="spread">
        <div className="leaf">
          <div className="ruled">{children}</div>
        </div>
        <div className="lining">
          <Marble recipe={BOOKS.bukhari} w={1120} h={1470} />
          {label}
        </div>
      </div>
    </main>
  );
}
