import Dashboard from "./dashboard";

export const dynamic = "force-dynamic";

export default function Home() {
  const today = new Date().toISOString().slice(0, 10);
  return <Dashboard today={today} />;
}
