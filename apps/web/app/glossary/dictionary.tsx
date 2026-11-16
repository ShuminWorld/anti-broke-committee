"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { entries } from "../glossary-entries";

const categories = ["전체", ...new Set(entries.map(entry => entry.category))];
function searchable(text: string) {
  return text.normalize("NFKC").toLocaleLowerCase("ko").replace(/\s+/g, " ").trim();
}

export default function Dictionary() {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("전체");
  const search = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let pending = 0;
    function revealHash() {
      let id: string;
      try { id = decodeURIComponent(window.location.hash.slice(1)); }
      catch { return; }
      if (!entries.some(entry => entry.id === id)) return;
      setQuery("");
      setCategory("전체");
      cancelAnimationFrame(pending);
      pending = requestAnimationFrame(() => {
        const target = document.getElementById(id);
        target?.focus({ preventScroll: true });
        target?.scrollIntoView({ block: "start" });
      });
    }
    pending = requestAnimationFrame(revealHash);
    window.addEventListener("hashchange", revealHash);
    return () => {
      cancelAnimationFrame(pending);
      window.removeEventListener("hashchange", revealHash);
    };
  }, []);

  const words = searchable(query).split(" ").filter(Boolean);
  const results = entries.filter(entry =>
    (category === "전체" || entry.category === category) &&
    words.every(word => searchable([
      entry.title, ...entry.aliases, entry.description, entry.example, entry.reading,
    ].join(" ")).includes(word)));

  function reset() {
    clearHash();
    setQuery("");
    setCategory("전체");
    search.current?.focus();
  }

  function clearHash() {
    if (window.location.hash) {
      window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);
    }
  }

  return <main className="dictionary">
    <header className="masthead">
      <Link href="/" className="brand"><span>파산방지위원회<small>Anti-Broke Committee</small></span></Link>
      <nav aria-label="주요 메뉴">
        <Link href="/">시장 개요</Link><Link href="/#explorer">지표 탐색</Link>
        <Link href="/correlation">상관관계 분석</Link><Link href="/risks">위험 모니터</Link>
        <Link href="/validation">역사적 검증</Link><Link href="/reports">보고서</Link>
        <Link href="/operations">운영</Link><Link href="/glossary" aria-current="page">용어사전</Link>
      </nav>
    </header>
    <section className="dictionary-intro">
      <h1>용어사전</h1>
      <p>경제 지표와 분석 용어를 쉬운 뜻과 숫자 예시로 살펴보세요.</p>
      <label htmlFor="dictionary-search">용어 검색</label>
      <div className="dictionary-search">
        <input ref={search} id="dictionary-search" type="search" value={query}
          placeholder="콜금리, 퍼센트포인트, Pearson…"
          aria-controls="dictionary-results" onChange={event => {
            clearHash();
            setQuery(event.target.value);
          }} />
        {(query || category !== "전체") && <button type="button" onClick={reset}>초기화</button>}
      </div>
      <div className="dictionary-categories" role="group" aria-label="용어 분야">
        {categories.map(item => <button key={item} type="button" aria-pressed={category === item}
          onClick={() => {
            clearHash();
            setCategory(item);
          }}>{item}</button>)}
      </div>
      <p className="dictionary-count" role="status" aria-live="polite">검색 결과 {results.length}개</p>
    </section>
    <div id="dictionary-results">
      {results.length === 0 ? <div className="dictionary-empty">
        <p>일치하는 용어가 없습니다. 다른 이름이나 지표 코드를 입력해 보세요.</p>
        <button type="button" onClick={reset}>전체 용어 보기</button>
      </div> : results.map(entry => <article id={entry.id} key={entry.id} tabIndex={-1} className="dictionary-entry">
        <div className="dictionary-entry-title">
          <h2><a href={"#" + entry.id}>{entry.title}</a></h2><span>{entry.category}</span>
        </div>
        {entry.aliases.filter(alias => alias !== entry.title).length > 0 &&
          <p className="dictionary-aliases">{entry.aliases.filter(alias => alias !== entry.title).join(" · ")}</p>}
        <p className="dictionary-definition">{entry.description}</p>
        <dl>
          <div><dt>예시</dt><dd>{entry.example}</dd></div>
          <div><dt>읽는 법</dt><dd>{entry.reading}</dd></div>
        </dl>
        {entry.sources.length > 0 && <p className="dictionary-sources">출처{" "}
          {entry.sources.map((source, index) => <span key={source.url}>
            {index > 0 && " · "}<a href={source.url} target="_blank" rel="noreferrer">{source.title} ↗</a>
          </span>)}
        </p>}
      </article>)}
    </div>
    <footer><Link href="/">대시보드로 돌아가기</Link><a href="#dictionary-search">용어 검색으로 이동</a></footer>
  </main>;
}
