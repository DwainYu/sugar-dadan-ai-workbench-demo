/** 加载指示器。用原生 <progress> 作为语义基础，读屏软件能正确播报"正在进行中"。 */
export function Spinner({ label }: { label: string }) {
  return <progress className="spinner" aria-label={label} />
}
