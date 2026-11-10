import "./lab.css";
import CorrelationLab from "./lab";

export const dynamic = "force-dynamic";

export default function CorrelationPage() {
  return <CorrelationLab today={new Date().toISOString().slice(0, 10)} />;
}
