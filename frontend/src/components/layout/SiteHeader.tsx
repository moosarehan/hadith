import { Header } from "@/components/layout/Header";
import { hasSession } from "@/lib/auth/session";

/** The top line of a page. `still`: it lies on the page and scrolls away with it. */
export async function SiteHeader({ still = false }: { still?: boolean }) {
  return <Header signedIn={await hasSession()} still={still} />;
}
