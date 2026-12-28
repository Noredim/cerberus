import { useEffect, useState } from 'react';
import Modal from '../../components/modals/Modal';
import { Button } from '../../components/ui/Button';
import { Printer } from 'lucide-react';

export interface ReportPrintConfig {
  imprimirAnalitico: boolean;
  mostrarCustos: boolean;
  mostrarApenasCusto: boolean;
}

interface ReportConfigModalProps {
  isOpen: boolean;
  isKitsAnalysis: boolean;
  onClose: () => void;
  onConfirm: (config: ReportPrintConfig) => void;
}

export const DEFAULT_REPORT_CONFIG: ReportPrintConfig = {
  imprimirAnalitico: false,
  mostrarCustos: false,
  mostrarApenasCusto: false,
};

export function ReportConfigModal({
  isOpen,
  isKitsAnalysis,
  onClose,
  onConfirm,
}: ReportConfigModalProps) {
  const [imprimirAnalitico, setImprimirAnalitico] = useState(false);
  const [mostrarCustos, setMostrarCustos] = useState(false);
  const [mostrarApenasCusto, setMostrarApenasCusto] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setImprimirAnalitico(false);
      setMostrarCustos(false);
      setMostrarApenasCusto(false);
    }
  }, [isOpen]);

  const handleConfirm = () => {
    onConfirm({
      imprimirAnalitico: isKitsAnalysis ? imprimirAnalitico : false,
      mostrarCustos: isKitsAnalysis && imprimirAnalitico && !mostrarApenasCusto ? mostrarCustos : false,
      mostrarApenasCusto: isKitsAnalysis && imprimirAnalitico ? mostrarApenasCusto : false,
    });
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Configurar Relatório"
      description="Escolha as opções de exibição antes de gerar a pré-visualização do relatório."
      maxWidth="md"
    >
      <div className="space-y-4">
        {isKitsAnalysis ? (
          <div className="space-y-3">
            <label className="flex items-start gap-3 p-3 rounded-lg border border-border-subtle bg-bg-deep/50 cursor-pointer select-none hover:bg-bg-deep transition-colors">
              <input
                type="checkbox"
                checked={imprimirAnalitico}
                onChange={(e) => setImprimirAnalitico(e.target.checked)}
                className="mt-0.5 w-4 h-4 rounded border-border-subtle text-brand-primary focus:ring-brand-primary/30 cursor-pointer"
              />
              <div>
                <span className="text-sm font-semibold text-text-primary block">
                  Imprimir analítico
                </span>
                <span className="text-xs text-text-muted">
                  Inclui o detalhamento dos produtos/serviços que compõem cada kit nas soluções.
                </span>
              </div>
            </label>

            <label
              className={`flex items-start gap-3 p-3 rounded-lg border border-border-subtle transition-colors select-none ${
                !imprimirAnalitico || mostrarApenasCusto
                  ? 'opacity-50 cursor-not-allowed bg-bg-deep/20'
                  : 'bg-bg-deep/50 cursor-pointer hover:bg-bg-deep'
              }`}
            >
              <input
                type="checkbox"
                checked={mostrarCustos}
                disabled={!imprimirAnalitico || mostrarApenasCusto}
                onChange={(e) => setMostrarCustos(e.target.checked)}
                className="mt-0.5 w-4 h-4 rounded border-border-subtle text-brand-primary focus:ring-brand-primary/30 cursor-pointer disabled:cursor-not-allowed"
              />
              <div>
                <span className="text-sm font-semibold text-text-primary block">
                  Mostrar custos
                </span>
                <span className="text-xs text-text-muted">
                  Acrescenta a coluna de custo unitário no detalhamento dos produtos.
                </span>
              </div>
            </label>

            <label
              className={`flex items-start gap-3 p-3 rounded-lg border border-border-subtle transition-colors select-none ${
                !imprimirAnalitico
                  ? 'opacity-50 cursor-not-allowed bg-bg-deep/20'
                  : 'bg-bg-deep/50 cursor-pointer hover:bg-bg-deep'
              }`}
            >
              <input
                type="checkbox"
                checked={mostrarApenasCusto}
                disabled={!imprimirAnalitico}
                onChange={(e) => setMostrarApenasCusto(e.target.checked)}
                className="mt-0.5 w-4 h-4 rounded border-border-subtle text-brand-primary focus:ring-brand-primary/30 cursor-pointer disabled:cursor-not-allowed"
              />
              <div>
                <span className="text-sm font-semibold text-text-primary block">
                  Mostrar apenas custo
                </span>
                <span className="text-xs text-text-muted">
                  Exibe somente os valores de custo nos itens, totais e resultado final.
                </span>
              </div>
            </label>
          </div>
        ) : (
          <div className="p-3 rounded-lg border border-border-subtle bg-bg-deep/50 text-xs text-text-muted">
            Este comparativo não utiliza Kits de Oportunidades e será gerado no formato resumido padrão.
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-3 border-t border-border-subtle">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="button" onClick={handleConfirm} className="gap-2">
            <Printer className="w-4 h-4" />
            Gerar relatório
          </Button>
        </div>
      </div>
    </Modal>
  );
}
