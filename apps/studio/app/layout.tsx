import type {ReactNode} from "react";
import "./studio.css";

export const metadata = {title:"Chart Chandler · Local studio"};

export default function RootLayout({children}:{children:ReactNode}) {
  return <html lang="en"><body>{children}</body></html>;
}
