from fastapi import APIRouter
from routes.clientes import router as clientes_router
from routes.propriedades import router as propriedades_router
from routes.dashboard import router as dashboard_router
from routes.ccir import router as ccir_router
from routes.processamento import router as processamento_router
from routes.levantamento import router as levantamento_router
from routes.auth import router as auth_router
from routes.nuvem import router as nuvem_router
from routes.atualizacao import router as atualizacao_router
from routes.arquivos import router as arquivos_router
from routes.matriculas_triagem import router as matriculas_triagem_router
from routes.desenhos import router as desenhos_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(clientes_router)
router.include_router(propriedades_router)
router.include_router(dashboard_router)
router.include_router(ccir_router)
router.include_router(processamento_router)
router.include_router(levantamento_router)
router.include_router(nuvem_router)
router.include_router(atualizacao_router)
router.include_router(arquivos_router)
router.include_router(matriculas_triagem_router)
router.include_router(desenhos_router)
