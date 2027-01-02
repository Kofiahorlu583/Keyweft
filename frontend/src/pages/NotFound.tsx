import { Link } from 'react-router-dom'

export function NotFound() {
  return (
    <div className="mx-auto max-w-md px-6 py-24 text-center">
      <h1 className="text-[18px] font-semibold">Page not found</h1>
      <p className="mt-1 text-fg-2">There is nothing at this address.</p>
      <p className="mt-4"><Link to="/app" className="text-accent underline underline-offset-2">Go to the overview</Link></p>
    </div>
  )
}
