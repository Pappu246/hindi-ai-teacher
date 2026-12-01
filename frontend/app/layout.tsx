import type { Metadata } from 'next';
import './globals.css';
export const metadata: Metadata = { title: 'Hindi AI Teacher', description: 'Verified Hindi/Hinglish explainer videos for students.' };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang='hi'><body>{children}</body></html>;
}
