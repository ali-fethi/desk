// Page d'entrée pendant le prototypage : choisir l'expérience à tester.
export default function Chooser() {
  return (
    <div className="p-root" style={{ minHeight: '100vh' }}>
      <div className="p-wrap" style={{ maxWidth: 900, paddingTop: '10vh' }}>
        <div className="p-small p-muted">Desk · prototypes de refonte, même moteur, même identité</div>
        <h1 style={{ margin: '8px 0 24px' }}>Deux expériences à comparer</h1>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: 16 }}>
          <a className="p-entry" href="#/a" style={{ minHeight: 190, padding: 22 }}>
            <span>Prototype A</span><b style={{ fontSize: 22 }}>Le Journal</b>
            <span style={{ color: 'var(--ink-2)', fontSize: 15, lineHeight: 1.5 }}>Une découverte, puis une analyse qui se déplie à la lecture. On manipule dans le texte. Le professeur reste à portée de main, dans un panneau qu'on ouvre et referme.</span>
          </a>
          <a className="p-entry" href="#/b" style={{ minHeight: 190, padding: 22 }}>
            <span>Prototype B</span><b style={{ fontSize: 22 }}>La Conversation</b>
            <span style={{ color: 'var(--ink-2)', fontSize: 15, lineHeight: 1.5 }}>On part d'une question. Le Desk répond par blocs vivants (chiffres, curseurs, démonstrations) qu'on fait apparaître à la demande. Le professeur parle dans le même fil.</span>
          </a>
        </div>
        <p className="p-small p-muted" style={{ marginTop: 22 }}>À tester dans les deux : ouvrir un sujet depuis l'accueil, manipuler une hypothèse, interroger le professeur, passer au mode travail. <a href="#/feed">Interface V0</a></p>
      </div>
    </div>
  )
}
