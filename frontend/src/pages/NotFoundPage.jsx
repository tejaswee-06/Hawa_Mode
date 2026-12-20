import { Empty, PageHead } from '../components/app/ui'

export default function NotFoundPage() {
  return (
    <div className="page">
      <PageHead eyebrow="404" title="This page took a" em="wrong turn." />
      <Empty title="We could not find that page" to="/app" cta="Go to the planner">
        Check the address, or head back to the planner.
      </Empty>
    </div>
  )
}
