import Validation from "./validation";
import "./validation.css";

export const dynamic = "force-dynamic";

export default function ValidationPage() {
  const now = new Date();
  const today = now.toISOString().slice(0, 10);
  now.setUTCDate(0);
  return <Validation today={today} lastMonthEnd={now.toISOString().slice(0, 10)} />;
}
