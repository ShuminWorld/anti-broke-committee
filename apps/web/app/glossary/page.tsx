import type { Metadata } from "next";
import Dictionary from "./dictionary";
import "./glossary.css";

export const metadata: Metadata = {
  title: "용어사전 | 파산방지위원회",
  description: "경제 지표와 분석 용어를 쉬운 뜻, 숫자 예시와 출처로 알아봅니다.",
};

export default function GlossaryPage() {
  return <Dictionary />;
}
