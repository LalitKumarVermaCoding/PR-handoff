import { Badge } from './Code.jsx'

export default function FileList({ files, selected, onSelect }) {
  return (
    <aside className="filelist">
      {files.map((f) => (
        <button key={f.path} className={selected === f.path ? 'on' : ''} onClick={() => onSelect(f.path)} title={f.path}>
          <Badge type={f.type} />
          <span className="fname">
            {f.path.split('/').pop()}
            <span className="dir">{f.path.split('/').slice(0, -1).join('/')}</span>
          </span>
          {f.conflict && <span className="warnmark">⚠</span>}
        </button>
      ))}
    </aside>
  )
}
