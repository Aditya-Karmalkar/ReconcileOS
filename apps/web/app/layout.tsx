import type {Metadata} from "next"
import "./style.css"

export const metadata: Metadata = {
  title:"ReconcileOS",
  description:"Invoice reconciliation and exception resolution for accounts payable.",
}

export default function RootLayout({children}:{children:React.ReactNode}) {
  return <html lang="en"><body>{children}</body></html>
}
