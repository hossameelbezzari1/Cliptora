import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

export default function NoteMarkdown({ content }: { content: string }) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml components={{
      a: ({ href, children }) => (
        <a href={href} rel="noopener noreferrer" target="_blank"
          onPointerDown={event => event.stopPropagation()} onDoubleClick={event => event.stopPropagation()}>
          {children}
        </a>
      ),
    }}>
      {content}
    </ReactMarkdown>
  )
}
