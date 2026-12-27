import { ArrowLeft } from "lucide-react";
import { useEffect, useState } from "react";
import {
  fetchDocument,
  fetchRuleReport,
  messageOf,
  type DocumentDetail,
  type RuleReport,
  type RuleResult,
} from "../api/client";
import { RULE_STATUS_LABELS, RuleCounts, RuleDetails } from "./InstitutionPanel";
import { ProfileSelect, useProfiles } from "./ProfileSelect";
import { Sidebar } from "./Sidebar";

/** Seçilen kurumun raporu; yeni seçimde eskisi gösterilmez. */
function useReport(documentId: number, profileId: number | null, onError: (m: string) => void) {
  const [report, setReport] = useState<RuleReport | null>(null);
  useEffect(() => {
    if (profileId === null) return;
    let current = true;
    fetchRuleReport(documentId, profileId).then(
      (value) => current && setReport(value),
      (reason: unknown) => current && onError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, [documentId, profileId, onError]);
  return report?.profile_id === profileId ? report : null;
}

/** Aynı belgeyi iki kurumun kurallarına göre yan yana gösterir. */
export function Comparison({ id, appName }: { id: number; appName: string }) {
  const source = useProfiles();
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [left, setLeft] = useState<number | null>(null);
  const [right, setRight] = useState<number | null>(null);

  useEffect(() => {
    let current = true;
    fetchDocument(id).then(
      (value) => {
        if (!current) return;
        setDetail(value);
        setLeft(value.profile_id);
      },
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, [id]);

  const reports = [useReport(id, left, setError), useReport(id, right, setError)] as const;
  const ready = reports[0] && reports[1] ? ([reports[0], reports[1]] as const) : null;
  const topics = ready
    ? [...new Set(ready.flatMap((report) => report.results.map((item) => item.topic)))]
    : [];
  const problem = error ?? source.error;

  return (
    <div className="layout">
      <Sidebar appName={appName} />
      <main className="page wide">
        <a className="back" href={`#/belge/${id}/kurum`}>
          <ArrowLeft size={18} aria-hidden /> Belgeye dön
        </a>
        <h1>Kurum karşılaştırması</h1>
        {detail && <p>{detail.title}</p>}
        <div className="form form-row">
          <ProfileSelect
            label="Birinci kurum"
            value={left}
            empty="Seçin"
            source={source}
            onChange={setLeft}
            onError={setError}
          />
          <ProfileSelect
            label="İkinci kurum"
            value={right}
            empty="Seçin"
            source={source}
            onChange={setRight}
            onError={setError}
          />
        </div>
        <p className="muted">Karşılaştırma, belge için seçtiğiniz kurumu değiştirmez.</p>
        {problem && (
          <p className="notice error" role="alert">
            {problem}
          </p>
        )}
        {left === null || right === null ? (
          <p>Karşılaştırmak için iki kurum seçin.</p>
        ) : left === right ? (
          <p>İki farklı kurum seçin.</p>
        ) : ready ? (
          <table className="comparison rule-comparison">
            <thead>
              <tr>
                <th scope="col">Kural</th>
                {ready.map((report) => (
                  <th key={report.profile_id} scope="col">
                    {report.profile_name}
                    <RuleCounts report={report} />
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {topics.map((topic) => (
                <tr key={topic}>
                  <th scope="row">{topic}</th>
                  {ready.map((report) => (
                    <td key={report.profile_id} data-label={report.profile_name}>
                      <Cell results={report.results.filter((item) => item.topic === topic)} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          !problem && <p role="status">Kurallar denetleniyor…</p>
        )}
      </main>
    </div>
  );
}

function Cell({ results }: { results: RuleResult[] }) {
  if (!results.length) return <span className="muted">Bu konuda kural yok</span>;
  return results.map((item) => (
    <div key={item.rule_id} className="rule-cell">
      <span className={`rule-status ${item.status}`}>{RULE_STATUS_LABELS[item.status]}</span>
      <p>{item.message}</p>
      {item.status === "failed" && <RuleDetails result={item} />}
      <p className="muted small">
        Kural: {item.description}
        {item.source_clause && ` (${item.source_clause.split(":")[0]})`}
      </p>
    </div>
  ));
}
