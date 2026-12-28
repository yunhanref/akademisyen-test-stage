import { Upload } from "lucide-react";
import type { DocumentSummary } from "../api/client";
import { HeroArt } from "./HeroArt";
import { Sidebar } from "./Sidebar";

const STEPS = [
  ["Belgeyi yükleyin", "Word veya PDF. Bölümleri, atıfları ve kaynakçayı uygulama bulur."],
  ["Bulgulara bakın", "Her bulgu metinde işaretlenir, yanında dayanağı ve ne yapılacağı yazar."],
  ["Düzeltip teslim edin", "Dosyanız değiştirilmez. Neyi düzelteceğinize siz karar verirsiniz."],
];

const CHECKS = [
  ["Atıflar", "Metindeki atıfları kaynakçayla karşılaştırır, karşılığı olmayanı gösterir."],
  ["Kaynaklar", "Kaynağın gerçekten var olduğunu ve geri çekilip çekilmediğini araştırır."],
  ["Stil", "Atıfları ve kaynakçayı APA veya IEEE biçiminde gösterir."],
  ["Kurum kuralları", "Belgeyi kurumunuzun yazım kılavuzuna göre denetler."],
  ["Yapay zekâ", "Özeti, giriş ile sonucun uyumunu ve akademik dili yorumlar."],
];

/** Sitenin açılış sayfası */
export function Home({ appName, documents }: { appName: string; documents: DocumentSummary[] }) {
  const latest = documents[0];
  return (
    <div className="layout">
      <Sidebar appName={appName} current="home" />
      <main className="home">
        <section className="hero">
          <div>
            <h1>{appName}</h1>
            <p className="lead">
              Makalenizi teslim etmeden önce atıflarını, kaynaklarını ve kurum kurallarını
              denetleyin. Her bulgunun dayanağını metnin yanında görün.
            </p>
            <div className="actions">
              <a className="button primary" href="#/belgeler">
                <Upload size={18} aria-hidden /> Belge yükle
              </a>
              <a className="button" href="#/kurumlar">
                Kurum kurallarına bak
              </a>
            </div>
            {latest && (
              <p className="resume">
                Son yüklediğiniz belge: <a href={`#/belge/${latest.id}`}>{latest.title}</a>
              </p>
            )}
          </div>
          <HeroArt />
        </section>

        <section className="home-section">
          <h2>Üç adımda denetim</h2>
          <ol className="path">
            {STEPS.map(([title, text]) => (
              <li key={title}>
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section className="home-section">
          <h2>Neleri denetler?</h2>
          <div className="checks-area">
            <dl className="checks">
              {CHECKS.map(([title, text]) => (
                <div key={title}>
                  <dt>{title}</dt>
                  <dd>{text}</dd>
                </div>
              ))}
            </dl>
            <aside className="ink-panel">
              <h3>Belgeniz sizde kalır</h3>
              <p>Yüklediğiniz dosya bu bilgisayarda saklanır.</p>
              <p>
                Künye doğrulamayı siz başlatırsınız, yalnızca kaynakça bilgileri gönderilir. Yapay
                zekâya gidecek metni de önce görür, sonra onaylarsınız.
              </p>
            </aside>
          </div>
        </section>
      </main>
    </div>
  );
}
