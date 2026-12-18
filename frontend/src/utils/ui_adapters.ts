/**
 * Padrão Único de Modais e Adapters para Web Components do UI Kit.
 * Todo <ui-modal> / <ui-dialog> herda automaticamente o layout compacto,
 * scroll interno seguro, rodapé inteligente e tamanhos canônicos.
 */

export type TamanhoModal = 'pequeno' | 'medio' | 'grande' | 'extra-grande';

export interface GarantirModalOpcoes {
  id: string;
  titulo: string;
  tamanho?: TamanhoModal;
  densidade?: 'compacta' | 'padrao';
  bodyFlush?: boolean;
  htmlBody?: string;
}

export const garantirModalPadrao = (opts: GarantirModalOpcoes): HTMLElement & { abrir?: () => void; fechar?: () => void; aberto?: boolean } => {
  let modal = document.getElementById(opts.id) as (HTMLElement & { abrir?: () => void; fechar?: () => void; aberto?: boolean }) | null;
  if (!modal) {
    modal = document.createElement('ui-modal') as HTMLElement & { abrir?: () => void; fechar?: () => void; aberto?: boolean };
    modal.id = opts.id;
    document.body.appendChild(modal);
  }
  modal.setAttribute('titulo', opts.titulo);
  modal.setAttribute('tamanho', opts.tamanho ?? 'medio');
  if (opts.densidade) {
    modal.setAttribute('densidade', opts.densidade);
  } else {
    modal.removeAttribute('densidade');
  }
  if (opts.bodyFlush) {
    modal.setAttribute('body-flush', '');
  } else {
    modal.removeAttribute('body-flush');
  }
  if (opts.htmlBody !== undefined) {
    modal.innerHTML = opts.htmlBody;
  }
  patchModalShadow(modal);
  return modal;
};

export const patchModalShadow = (modalEl: HTMLElement) => {
  const shadow = modalEl.shadowRoot;
  if (!shadow) return;

  const footer = shadow.querySelector('.ui-modal__footer') as HTMLElement | null;
  if (footer) {
    const temFooter = Boolean(modalEl.querySelector('[slot="rodape"], [slot="footer"]'));
    footer.style.display = temFooter ? '' : 'none';
  }

  if (shadow.querySelector('#patch-modal-dimensoes')) return;

  const dialog = shadow.querySelector('.ui-modal__dialog');
  const header = shadow.querySelector('.ui-modal__header');
  const titulo = shadow.querySelector('.ui-modal__titulo');
  const body = shadow.querySelector('.ui-modal__body');

  if (dialog) dialog.setAttribute('part', 'dialog');
  if (header) header.setAttribute('part', 'header');
  if (titulo) titulo.setAttribute('part', 'titulo');
  if (body) body.setAttribute('part', 'body');
  if (footer) footer.setAttribute('part', 'footer');

  const style = document.createElement('style');
  style.id = 'patch-modal-dimensoes';
  style.textContent = `
    :host {
      --modal-pad-x: var(--ui-modal-padding-x, 14px);
      z-index: var(--ui-z-modal, 1000);
    }
    .ui-modal__dialog {
      max-width: min(var(--ui-modal-largura, 680px), var(--ui-modal-max-largura, 94vw)) !important;
      width: var(--ui-modal-width, 94%) !important;
      box-sizing: border-box !important;
      transition: max-width 0.2s cubic-bezier(0.4, 0, 0.2, 1), width 0.2s ease !important;
    }
    :host([tamanho="pequeno"]) .ui-modal__dialog,
    :host([tamanho="sm"]) .ui-modal__dialog {
      max-width: min(var(--ui-modal-largura, 460px), var(--ui-modal-max-largura, 94vw)) !important;
    }
    :host([tamanho="medio"]) .ui-modal__dialog,
    :host([tamanho="md"]) .ui-modal__dialog {
      max-width: min(var(--ui-modal-largura, 680px), var(--ui-modal-max-largura, 94vw)) !important;
    }
    :host([tamanho="grande"]) .ui-modal__dialog,
    :host([tamanho="lg"]) .ui-modal__dialog {
      max-width: min(var(--ui-modal-largura, 920px), var(--ui-modal-max-largura, 94vw)) !important;
    }
    :host([tamanho="extra-grande"]) .ui-modal__dialog,
    :host([tamanho="xl"]) .ui-modal__dialog {
      max-width: min(var(--ui-modal-largura, 1080px), var(--ui-modal-max-largura, 95vw)) !important;
    }
    .ui-modal__header {
      padding: var(--ui-modal-header-py, 3px) var(--modal-pad-x) !important;
      min-height: var(--ui-modal-header-min-h, 30px) !important;
      box-sizing: border-box !important;
    }
    .ui-modal__titulo {
      font-size: 13px !important;
      font-weight: 700 !important;
      line-height: 1.2 !important;
      letter-spacing: -0.01em !important;
      color: #ffffff !important;
    }
    .ui-modal__close {
      width: 24px !important;
      height: 24px !important;
      min-height: 24px !important;
      padding: 0 !important;
      display: inline-flex !important;
      align-items: center !important;
      justify-content: center !important;
    }
    .ui-modal__body {
      padding: var(--ui-modal-body-py, 12px) var(--modal-pad-x) !important;
      max-height: calc(100vh - 150px) !important;
      overflow-y: auto !important;
      scrollbar-gutter: stable !important;
      box-sizing: border-box !important;
    }
    :host([body-flush]) .ui-modal__body {
      padding-top: 0 !important;
      padding-bottom: 0 !important;
      scrollbar-gutter: auto !important;
    }
    .ui-modal__footer {
      padding: var(--ui-modal-footer-py, 6px) var(--modal-pad-x) !important;
      min-height: var(--ui-modal-footer-min-h, 38px) !important;
      box-sizing: border-box !important;
    }
    @media (max-width: 640px) {
      .ui-modal__dialog {
        max-width: calc(100vw - 20px) !important;
        width: calc(100vw - 20px) !important;
      }
      .ui-modal__body {
        max-height: calc(100vh - 130px) !important;
      }
    }
  `;
  shadow.appendChild(style);
};

export const aplicarPatchesUI = () => {
  // Hook no protótipo de UIModal para suporte a larguras e densidade
  const ModalClass = customElements.get('ui-modal');
  if (ModalClass?.prototype) {
    const origConnected = ModalClass.prototype.connectedCallback;
    ModalClass.prototype.connectedCallback = function() {
      if (origConnected) origConnected.apply(this, arguments);
      patchModalShadow(this);
    };
    const origAbrir = ModalClass.prototype.abrir;
    ModalClass.prototype.abrir = function() {
      patchModalShadow(this);
      if (origAbrir) return origAbrir.apply(this, arguments);
    };
  }

  // Varre modais existentes no DOM
  const varrerModais = () => {
    document.querySelectorAll<HTMLElement>('ui-modal, ui-dialog').forEach(patchModalShadow);
  };

  varrerModais();

  // Observer para novos modais injetados via SPA
  const observer = new MutationObserver((mutations) => {
    let deveVarrer = false;
    for (const m of mutations) {
      if (m.addedNodes.length > 0) {
        deveVarrer = true;
        break;
      }
    }
    if (deveVarrer) {
      varrerModais();
    }
  });

  observer.observe(document.body, { childList: true, subtree: true });
};
