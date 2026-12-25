import "./globals.css";
export const metadata = {
  title: "NEXUS 3D | Crowd intelligence",
  description: "Spatial occupancy monitoring by Vyom Wadhwani",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
