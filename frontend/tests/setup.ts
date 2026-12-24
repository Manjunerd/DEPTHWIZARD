class RO { observe() {} unobserve() {} disconnect() {} }
;(globalThis as any).ResizeObserver = RO
;(URL as any).createObjectURL = () => 'blob:mock'
Element.prototype.setPointerCapture = () => {}
Element.prototype.scrollIntoView = () => {}
HTMLCanvasElement.prototype.getContext = (() => null) as any
