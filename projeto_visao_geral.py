import streamlit as st
from funcoes_auxiliares import (
    conectar_mongo_cepf_gestao, 
    sidebar_projeto, 
    calcular_status_projetos, 
    calcular_status_atividade, 
    registrar_estatistica_sessao, 
    add_permissao_drive, 
    obter_servico_drive,
    obter_ou_criar_pasta,
    obter_pasta_projeto,
    enviar_arquivo_drive,
    gerar_link_drive,
    renomear_pasta_projeto
)


import pandas as pd
import streamlit_shadcn_ui as ui
import datetime
import time
import bson
import io
import re
from bson import ObjectId
from zoneinfo import ZoneInfo
from st_rsuite import date_picker

# Google Drive API
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload









###########################################################################################################
# CONFIGURAÇÕES DO STREAMLIT
###########################################################################################################

st.set_page_config(page_title="Visão Geral", page_icon=":material/home:")



# ###################################################################################################
# SIDEBAR DA PÁGINA DO PROJETO
# ###################################################################################################

sidebar_projeto()







###########################################################################################################
# CONEXÃO COM O BANCO DE DADOS
###########################################################################################################

# Conexão com MongoDB
db = conectar_mongo_cepf_gestao()

# Coleções
col_pessoas = db["pessoas"]
col_projetos = db["projetos"]
col_editais = db["editais"]
# col_direcoes_estrategicas = db["direcoes_estrategicas"]
col_publicos = db["publicos"]
col_organizacoes = db["organizacoes"]   





# ###########################################################################################################
# # REGISTRO DE ESTATÍSTICA -  CONTABILIZAÇÃO DE VISITA
# ###########################################################################################################

# Registro +1 para o analytics interno
registrar_estatistica_sessao(db)




###########################################################################################################
# REGISTRO DE ÚLTIMO ACESSO DO PROJETO (FORMATO STRING DD/MM/YYYY)
###########################################################################################################

# Inicializa a flag de controle na sessão
if "ultimo_acesso_atualizado" not in st.session_state:
    st.session_state["ultimo_acesso_atualizado"] = False


# Executa apenas uma vez por sessão do usuário
if not st.session_state["ultimo_acesso_atualizado"]:

    #######################################################################################################
    # OBTÉM CÓDIGO DO PROJETO
    #######################################################################################################

    id_projeto = st.session_state.get("projeto_atual")

    if id_projeto:

        ###################################################################################################
        # GERA DATA NO FUSO AMERICA/SAO_PAULO (FORMATO STRING)
        ###################################################################################################

        agora_brasil = datetime.datetime.now(ZoneInfo("America/Sao_Paulo"))

        # Formata como dd/mm/yyyy
        data_formatada = agora_brasil.strftime("%d/%m/%Y")

        ###################################################################################################
        # ATUALIZA DOCUMENTO NO MONGODB
        ###################################################################################################

        col_projetos.update_one(
            {"_id": id_projeto},
            {
                "$set": {
                    "ultimo_acesso": data_formatada
                }
            }
        )

        ###################################################################################################
        # CONTROLE DE EXECUÇÃO
        ###################################################################################################

        st.session_state["ultimo_acesso_atualizado"] = True

        time.sleep(3)







###########################################################################################################
# FUNÇÕES
###########################################################################################################


# Validar email de contatos
def email_valido(email):
    padrao = r"^[\w\.-]+@[\w\.-]+\.\w+$"
    return re.match(padrao, email) is not None





###########################################################################################################
# CONTEXTO DO USUÁRIO
###########################################################################################################

# Verifica se o usuário logado é interno
usuario_interno = st.session_state.tipo_usuario in ["admin", "equipe"]



###########################################################################################################
# CARREGAMENTO DOS DADOS
###########################################################################################################



# Projeto

# ID do projeto atual
id_projeto_atual = st.session_state.get("projeto_atual")

if not id_projeto_atual:
    st.error("Nenhum projeto selecionado.")
    st.stop()

df_projeto = pd.DataFrame(
    list(col_projetos.find({"_id": id_projeto_atual}))
)

if df_projeto.empty:
    st.error("Projeto não encontrado no banco de dados.")
    st.stop()

# Facilita acesso aos dados
projeto = df_projeto.iloc[0].to_dict()


# Pessoas
df_pessoas = pd.DataFrame(list(col_pessoas.find()))

# Editais
df_editais = pd.DataFrame(list(col_editais.find()))

# Direções estratégicas
# df_direcoes_estrategicas = pd.DataFrame(list(col_direcoes_estrategicas.find()))

# Públicos
df_publicos = pd.DataFrame(list(col_publicos.find()))

# Organizações
df_organizacoes = pd.DataFrame(list(col_organizacoes.find()))



###########################################################################################################
# MAPA ID -> NOME DA ORGANIZAÇÃO
###########################################################################################################

# cria um dicionário para acessar rapidamente o nome da organização pelo _id
mapa_org_id_nome = {
    row["_id"]: row["nome_organizacao"]
    for _, row in df_organizacoes.iterrows()
}




###########################################################################################################
# NORMALIZAÇÃO DE IDs
###########################################################################################################

def normalizar_id(df):
    if "_id" in df.columns:
        df["_id"] = df["_id"].astype(str)
    return df


df_projeto = normalizar_id(df_projeto)
df_editais = normalizar_id(df_editais)
# df_direcoes_estrategicas = normalizar_id(df_direcoes_estrategicas)
df_publicos = normalizar_id(df_publicos)
df_organizacoes = normalizar_id(df_organizacoes)

###########################################################################################################
# CÁLCULO DE STATUS DO PROJETO
###########################################################################################################

df_projeto = calcular_status_projetos(df_projeto)



###########################################################################################################
# RELACIONAMENTO: PADRINHOS DO PROJETO
###########################################################################################################

# Filtra apenas usuários internos (admin e equipe)
df_pessoas_internos = df_pessoas[
    df_pessoas["tipo_usuario"].isin(["admin", "equipe"])
].copy()

# Seleciona apenas colunas necessárias
df_pessoas_proj = df_pessoas_internos[
    ["nome_completo", "projetos_ids"]
].copy()

# Garante que "projetos_ids" seja lista
df_pessoas_proj["projetos_ids"] = df_pessoas_proj["projetos_ids"].apply(
    lambda x: x if isinstance(x, list) else []
)

# Explode para uma linha por projeto
df_pessoas_proj = df_pessoas_proj.explode("projetos_ids")

# Remove registros inválidos
df_pessoas_proj = df_pessoas_proj.dropna(subset=["projetos_ids"])

# Converte os ObjectIds para string, para compatibilizar com df_projeto
df_pessoas_proj["projetos_ids"] = df_pessoas_proj["projetos_ids"].astype(str)

# Renomeia colunas
df_pessoas_proj = df_pessoas_proj.rename(columns={
    "projetos_ids": "_id",
    "nome_completo": "padrinho"
})

# Agrupa padrinhos por projeto
df_padrinhos = (
    df_pessoas_proj
    .groupby("_id")["padrinho"]
    .apply(lambda nomes: ", ".join(sorted(set(nomes))))
    .reset_index()
)

# Junta com o dataframe principal
df_projeto = df_projeto.merge(
    df_padrinhos,
    on="_id",
    how="left"
)








###########################################################################################################
# INTERFACE PRINCIPAL DA PÁGINA
###########################################################################################################


# Logo do sidebar
st.logo("images/ieb_logo.svg", size='large')


# Código e Sigla do projeto
st.header(f"{df_projeto['sigla'].values[0]} - {df_projeto['codigo'].values[0]}")


# Toggle do modo de edição
with st.container(horizontal=True, horizontal_alignment="right"):
    if usuario_interno:
        editar_cadastro = st.toggle("Editar", key="editar_cadastro_projeto")
    else:
        editar_cadastro = False



###########################################################################################################
# RECUPERA NOME DA ORGANIZAÇÃO DO PROJETO
###########################################################################################################

# pega o id da organização armazenado no projeto
id_org = df_projeto["id_organizacao"].values[0]

# busca o nome da organização usando o mapa
nome_org = mapa_org_id_nome.get(id_org, "")



# MODO DE VISUALIZAÇÃO
if not editar_cadastro:



    ###########################################################################################################
    # EXIBIÇÃO DOS DADOS DO PROJETO
    ###########################################################################################################

    st.write(f"**Edital:** {df_projeto['edital'].values[0]}")
    st.write(f"**Organização:** {nome_org}")
    st.write(f"**Nome do projeto:** {df_projeto['nome_do_projeto'].values[0]}")
    st.write(f"**Objetivo geral:** {df_projeto['objetivo_geral'].values[0]}")





    cols = st.columns(2)

    with cols[0]:


        # ---------- DIREÇÕES ESTRATÉGICAS ----------

        if "direcoes_estrategicas" in df_projeto.columns:

            direcoes = df_projeto["direcoes_estrategicas"].values[0]

        else:
            direcoes = None


        if direcoes:

            with st.popover("**Direções estratégicas**", type="tertiary"):

                for item in direcoes:

                    # Novo formato (dict com subcategorias)
                    if isinstance(item, dict):

                        tema = item.get("tema")
                        subcategorias = item.get("subcategorias", [])

                        st.write(f"**{tema}**")

                        if subcategorias:
                            for sub in subcategorias:
                                st.write(f"   - {sub}")

                    # Formato antigo (string)
                    elif isinstance(item, str):
                        st.write(f"- {item}")

        else:
            st.markdown(
                "**Direções estratégicas:** <span style='color:#c46a00; font-style:italic;'>não cadastradas</span>",
                unsafe_allow_html=True
            )




        # Beneficiários
        publicos = df_projeto['publicos'].values[0]
        if publicos:
            st.write("**Beneficiários:**", " / ".join(publicos))





        # ---------- RESPONSÁVEL(IS) (DERIVADO DA COLEÇÃO DE PESSOAS | SOMENTE BENEFICIÁRIOS) ----------

        id_projeto = str(projeto["_id"])

        df_responsaveis = df_pessoas[
            (df_pessoas["tipo_usuario"] == "beneficiario") &
            (
                df_pessoas["projetos_ids"].apply(
                    lambda x: isinstance(x, list) and
                    id_projeto in [str(item) for item in x]
                )
            )
        ]

        if df_responsaveis.empty:
            st.markdown(
                "**Responsável:** <span style='color:#c46a00; font-style:italic;'>não cadastrado</span>",
                unsafe_allow_html=True
            )
        else:
            nomes = ", ".join(sorted(df_responsaveis["nome_completo"].tolist()))
            st.write(f"**Responsável:** {nomes}")



        # Padrinho
        valor = df_projeto["padrinho"].values[0]
        if pd.isna(valor) or str(valor).strip() == "":
            st.markdown(
                "**Padrinho/Madrinha:** <span style='color:#c46a00; font-style:italic;'>não cadastrado</span>",
                unsafe_allow_html=True
            )
        else:
            st.write(f"**Padrinho/Madrinha:** {valor}")






    with cols[1]:


        # ---------- CONTRATOS ----------

        contratos = df_projeto["contratos"].values[0] if "contratos" in df_projeto.columns else None

        with cols[1]:


            if contratos:
                with st.popover("**Contrato**", type="tertiary"):
                    
                    for c in contratos:
                        st.markdown(
                            f"[**{c['descricao_contrato']}**]({c['url_contrato']})"
                        )
            else:
                st.markdown(
                    "**Contrato:** <span style='color:#c46a00; font-style:italic;'>não cadastrado</span>",
                    unsafe_allow_html=True
                )




        sub1, sub2 = st.columns([1, 6])

        with sub1:
            st.write("**Duração:**")
            st.write("**Início:**")
            st.write("**Fim:**")

        with sub2:
            st.write(f"{df_projeto['duracao'].values[0]} meses")
            st.write(f"{df_projeto['data_inicio_contrato'].values[0]}")
            st.write(f"{df_projeto['data_fim_contrato'].values[0]}")












    st.divider()










    # #############################################################################################
    # STATUS DO PROJETO
    # #############################################################################################



    status_projeto = df_projeto["status"].values[0]

    cores_status = {
        "Em dia": "green",
        "Atrasado": "orange",
        "Concluído": "green",
        "Cancelado": "gray",
        "Sem cronograma": "orange"
    }

    # Regras de mensagem
    if status_projeto == "Em dia":
        mensagem = "As parcelas e relatórios estão em dia"
    elif status_projeto == "Atrasado":
        mensagem = "As parcelas e relatórios estão em atraso"
    elif status_projeto in ["Concluído", "Cancelado", "Sem cronograma"]:
        mensagem = f"O projeto está {status_projeto.lower()}"
    else:
        mensagem = status_projeto  # fallback

    # Exibição
    st.markdown(
        f"#### :{cores_status.get(status_projeto, 'gray')}[{mensagem}]"
    )


    # #############################################################################################
    # MENSAGEM DO STATUS
    # #############################################################################################

    # Se o projeto já finalizou
    if status_projeto in ["Concluído", "Cancelado"]:
        if status_projeto == "Concluído":
            st.success("🎉 Parabéns! O projeto realizou todas as etapas e está concluído.")
        else:
            st.warning("Este projeto foi cancelado.")

    else:
        # Dados já calculados no df_projeto
        proximo_evento = df_projeto["proximo_evento"].values[0]
        data_proximo_evento = df_projeto["data_proximo_evento"].values[0]
        dias_atraso = df_projeto["dias_atraso"].values[0]

        # Caso não exista cronograma
        if pd.isna(proximo_evento):
            st.caption("Este projeto ainda não possui cronograma de Parcelas e Relatórios.")

        else:

            # # ???
            # # DEBUG: MANIPULAÇÃO DA DATA DE HOJE
            # hoje = datetime.date(2026, 4, 30)

            hoje = datetime.date.today()

            # Texto da data
            if pd.notna(data_proximo_evento):
                if data_proximo_evento == hoje:
                    texto_data = "previsto para hoje"
                else:
                    texto_data = f"previsto para **{data_proximo_evento.strftime('%d/%m/%Y')}**"
            else:
                texto_data = "com data não informada."



            # =====================================================================================
            # VERIFICA SE EXISTE RELATÓRIO EM ANÁLISE
            # =====================================================================================

            relatorios = projeto.get("relatorios", [])

            relatorio_em_analise = next(
                (
                    r for r in relatorios
                    if isinstance(r, dict)
                    and r.get("status_relatorio") == "em_analise"
                ),
                None
            )

            # =====================================================================================
            # MENSAGEM PRINCIPAL
            # =====================================================================================

            # PRIORIDADE: relatório em análise
            if relatorio_em_analise:

                numero_relatorio = relatorio_em_analise.get("numero", "?")

                st.write(
                    f"O **Relatório {numero_relatorio}** está **em análise**. "
                    "Aguarde o retorno da equipe do IEB."
                )

            # Próximo evento normal
            else:

                if str(proximo_evento).startswith("Parcela"):
                    st.write(
                        f"O próximo passo é o pagamento da **{proximo_evento.lower()}**, {texto_data}."
                    )

                elif str(proximo_evento).startswith("Relatório"):
                    st.write(
                        f"O próximo passo é o envio do **{proximo_evento.lower()}**, {texto_data}."
                    )



                # Atraso / antecedência
                if dias_atraso is not None:
                    if dias_atraso > 0:
                        st.write(f"O projeto acumula **{dias_atraso} dias** de atraso.")
                    elif dias_atraso < 0:
                        st.write(f"Faltam **{abs(dias_atraso)} dias**.")




    st.write('')
    st.write('')




    ###########################################################################################################
    # ATIVIDADES ATRASADAS
    ###########################################################################################################

    if status_projeto != "Cancelado":

        # Lista para armazenar atividades críticas
        atividades_criticas = []

        # Percorre a estrutura do plano de trabalho
        plano = projeto.get("plano_trabalho", {})
        componentes = plano.get("componentes", [])

        for comp in componentes:
            entregas = comp.get("entregas", [])

            for ent in entregas:
                atividades = ent.get("atividades", [])

                for atv in atividades:

                    # Calcula o status da atividade usando sua função
                    status = calcular_status_atividade(atv)

                    # Filtra apenas atividades atrasadas
                    if status in ["atrasada"]:
                        atividades_criticas.append({
                            "nome": atv.get("atividade", "Sem nome"),
                            "status": status
                        })

        # Exibe a seção apenas se houver atividades críticas
        if atividades_criticas:


            # Define singular ou plural automaticamente
            qtd = len(atividades_criticas)
            titulo = "atividade atrasada" if qtd == 1 else "atividades atrasadas"
            st.markdown(f"##### {qtd} {titulo}")

            if st.session_state.get("tipo_usuario") == "beneficiario":
               st.write("Relate o avanço da atividade ou solicite um **ajuste** de prazos na página de 'Atividades'.")

            for atv in atividades_criticas:

                # Exibe bolinha laranja maior + nome da atividade
                st.markdown(
                    f"""
                    <span style="display:flex; align-items:center; gap:8px; padding-bottom:10px">
                        <span style="
                            width:10px;
                            height:10px;
                            background-color:#E2660C;
                            border-radius:50%;
                            display:inline-block;
                            margin-botto:4px;
                        "></span>
                        <span>{atv['nome']}</span>
                    </span>
                    """,
                    unsafe_allow_html=True
                )

        st.divider()






    st.markdown('#### Anotações')


    # ============================================================
    # ANOTAÇÕES - DIÁLGO DE GERENCIAMENTO
    # ============================================================


    # Função do diálogo de gerenciar anotações  -------------------------------------
    @st.dialog("Gerenciar anotações", width="medium")
    def gerenciar_anotacoes():

        nova_tab, editar_tab = st.tabs(["Nova anotação", "Editar anotação"])

        # ========================================================
        # NOVA ANOTAÇÃO
        # ========================================================
        with nova_tab:

            tipo_anotacao = st.radio(
                "Tipo da anotação",
                options=["Interna", "Externa"],
                horizontal=True,
                key="tipo_anotacao_nova"
            )


            texto_anotacao = st.text_area(
                "Escreva aqui a anotação",
                height=150
            )

            st.write('')

            if st.button(
                "Salvar anotação",
                type="primary",
                icon=":material/save:",
                key="salvar_nova_anotacao"
            ):

                if not texto_anotacao.strip():
                    st.warning("A anotação não pode estar vazia.")
                    return

                anotacao = {
                    "id": str(bson.ObjectId()),
                    "data": datetime.datetime.now().strftime("%d/%m/%Y"),
                    "autor": st.session_state.nome,
                    "texto": texto_anotacao.strip(),
                    "tipo": tipo_anotacao.lower()
                }

                resultado = col_projetos.update_one(
                    {"_id": st.session_state.projeto_atual},
                    {"$push": {"anotacoes": anotacao}}
                )

                if resultado.modified_count == 1:
                    st.success("Anotação salva com sucesso!", icon=":material/check:")
                    time.sleep(2)
                    st.rerun()
                else:
                    st.error("Erro ao salvar anotação.")

        # ========================================================
        # EDITAR ANOTAÇÃO
        # ========================================================
        with editar_tab:

            anotacoes_local = (
                df_projeto["anotacoes"].values[0]
                if "anotacoes" in df_projeto.columns
                else []
            )

            # Filtrar somente anotações do usuário logado
            
            anotacoes_usuario = [
                a for a in anotacoes_local
                if a.get("autor") == st.session_state.nome
                and (usuario_interno or a.get("tipo") != "interna")
            ]

            
        
            if not anotacoes_usuario:
                st.write("Não há anotações de sua autoria para editar.")
                return

            # Selectbox amigável
            mapa_anotacoes = {
                f"{a['data']} — {a['texto'][:60]}": a
                for a in anotacoes_usuario
            }

            anotacao_label = st.selectbox(
                "Selecione a anotação",
                list(mapa_anotacoes.keys())
            )

            anotacao_selecionada = mapa_anotacoes[anotacao_label]

            # Tipo da anotação (interna / externa)
            tipo_anotacao_edicao = st.radio(
                "Tipo da anotação",
                options=["Interna", "Externa"],
                index=0 if anotacao_selecionada.get("tipo", "externa") == "externa" else 1,
                horizontal=True,
                key="tipo_anotacao_edicao"
            )


            novo_texto = st.text_area(
                "Editar anotação",
                value=anotacao_selecionada["texto"],
                height=150
            )
            
            st.write('')
            if st.button(
                "Salvar alterações",
                type="primary",
                icon=":material/save:",
                key="salvar_editar_anotacao"
            ):

                if not novo_texto.strip():
                    st.warning("A anotação não pode ficar vazia.")
                    return

                resultado = col_projetos.update_one(
                    {
                        "_id": st.session_state.projeto_atual,
                        "anotacoes.id": anotacao_selecionada["id"],
                    },
                    {
                        "$set": {
                            "anotacoes.$.texto": novo_texto.strip(),
                            "anotacoes.$.tipo": tipo_anotacao_edicao.lower()
                        }
                    }
                )

                if resultado.modified_count == 1:
                    st.success("Anotação atualizada com sucesso!", icon=":material/check:")
                    time.sleep(2)
                    st.rerun()
                else:
                    st.error("Erro ao atualizar anotação.")


    if usuario_interno:
        with st.container(horizontal=True, horizontal_alignment="right"):
            if st.button(
                "Gerenciar anotações",
                icon=":material/edit:",
                type="secondary",
                width=200,
                key="gerenciar_anotacoes"
            ):
                gerenciar_anotacoes()



    # ============================================================
    # ANOTAÇÕES - LISTAGEM
    # ============================================================



    anotacoes = (
        df_projeto["anotacoes"].values[0]
        if "anotacoes" in df_projeto.columns
        else []
    )

    # Regra de visibilidade
    if usuario_interno:
        anotacoes_visiveis = anotacoes
    else:
        anotacoes_visiveis = [
            a for a in anotacoes
            if a.get("tipo") != "interna"
        ]


    if not anotacoes_visiveis:
        st.caption("Não há anotações.")
    else:
        df_anotacoes = pd.DataFrame(anotacoes_visiveis)
        df_anotacoes = df_anotacoes[["data", "texto", "autor", "tipo"]]

        # Renomeia colunas para exibição
        df_anotacoes = df_anotacoes.rename(columns={
            "data": "Data",
            "texto": "Anotação",
            "autor": "Autor(a)",
            "tipo": "Tipo"
        })

        with st.container():
            ui.table(data=df_anotacoes, key="tabela_anotacoes_fixa")




    st.write('')
    st.write('')
    st.write('')












    # Visitas 
    st.markdown('#### Visitas')

    # ============================================================
    # VISITAS - DIÁLGO DE GERENCIAMENTO
    # ============================================================

    @st.dialog("Gerenciar visitas", width="medium")
    def gerenciar_visitas():

        nova_tab, editar_tab = st.tabs(["Nova visita", "Editar visita"])

        # ========================================================
        # NOVA VISITA
        # ========================================================
        with nova_tab:

            data_visita = st.text_input(
                "Data da visita *",
            )

            relato_visita = st.text_area(
                "Breve relato *",
                height=150
            )

            st.write('')
            if st.button(
                "Salvar visita",
                type="primary",
                icon=":material/save:",
                key="salvar_nova_visita"
            ):

                if not data_visita.strip() or not relato_visita.strip():
                    st.warning("Preencha a data da visita e o relato.")
                    return

                visita = {
                    "id": str(bson.ObjectId()),
                    "data_visita": data_visita.strip(),
                    "relato": relato_visita.strip(),
                    "autor": st.session_state.nome,
                }

                resultado = col_projetos.update_one(
                    {"_id": st.session_state.projeto_atual},
                    {"$push": {"visitas": visita}}
                )

                if resultado.modified_count == 1:
                    st.success("Visita registrada com sucesso!", icon=":material/check:")
                    time.sleep(2)
                    st.rerun()
                else:
                    st.error("Erro ao salvar visita.")

        # ========================================================
        # EDITAR VISITA
        # ========================================================
        with editar_tab:

            visitas_local = (
                df_projeto["visitas"].values[0]
                if "visitas" in df_projeto.columns
                else []
            )

            visitas_usuario = [
                v for v in visitas_local
                if v.get("autor") == st.session_state.nome
            ]

            if not visitas_usuario:
                st.write("Não há visitas de sua autoria para editar.")
                return

            mapa_visitas = {
                f"{v['data_visita']} — {v['relato'][:60]}": v
                for v in visitas_usuario
            }

            visita_label = st.selectbox(
                "Selecione a visita",
                list(mapa_visitas.keys())
            )

            visita_selecionada = mapa_visitas[visita_label]

            nova_data = st.text_input(
                "Data da visita *",
                value=visita_selecionada["data_visita"]
            )

            novo_relato = st.text_area(
                "Editar breve relato *",
                value=visita_selecionada["relato"],
                height=150
            )
            
            st.write('')
            if st.button(
                "Salvar alterações",
                type="primary",
                icon=":material/save:",
                key="salvar_editar_visita"
            ):

                if not nova_data.strip() or not novo_relato.strip():
                    st.warning("A data e o relato não podem ficar vazios.")
                    return

                resultado = col_projetos.update_one(
                    {
                        "_id": st.session_state.projeto_atual,
                        "visitas.id": visita_selecionada["id"],
                    },
                    {
                        "$set": {
                            "visitas.$.data_visita": nova_data.strip(),
                            "visitas.$.relato": novo_relato.strip(),
                        }
                    }
                )

                if resultado.modified_count == 1:
                    st.success("Visita atualizada com sucesso!", icon=":material/check:")
                    time.sleep(2)
                    st.rerun()
                else:
                    st.error("Erro ao atualizar visita.")



    # Botão para abrir o dialogo de gerenciar visitas (só pra usuários internos)

    if usuario_interno:
        with st.container(horizontal=True, horizontal_alignment="right"):
            if st.button(
                "Gerenciar visitas",
                icon=":material/edit:",
                type="secondary",
                width=200,
                key="gerenciar_visitas"
            ):
                gerenciar_visitas()





    # ============================================================
    # VISITAS — LISTAGEM
    # ============================================================

    visitas = (
        df_projeto["visitas"].values[0]
        if "visitas" in df_projeto.columns and df_projeto["visitas"].values[0]
        else []
    )

    if not visitas:
        st.caption("Não há visitas registradas.")
    else:
        df_visitas = pd.DataFrame(visitas)
        df_visitas = df_visitas[["data_visita", "relato", "autor"]]
        with st.container():
            ui.table(data=df_visitas, key="tabela_visitas_fixa")




    st.write('')
    st.write('')
    st.write('')




    # ============================================================
    # CONTATOS
    # ============================================================

    st.markdown("#### Contatos")

    # ============================================================
    # DIÁLOGO DE GERENCIAMENTO DE CONTATOS
    # ============================================================

    @st.dialog("Gerenciar contatos", width="medium")
    def gerenciar_contatos():

        # Abas para criar, editar e remover contatos
        nova_tab, editar_tab, remover_tab = st.tabs([
            "Novo contato",
            "Editar contato",
            "Remover contato"
        ])



        # ========================================================
        # NOVO CONTATO
        # ========================================================
        with nova_tab:

            # Campos do formulário
            nome = st.text_input("Nome *")
            funcao = st.text_input("Função no projeto *")
            telefone = st.text_input("Telefone")
            email = st.text_input("E-mail")

            assina_docs = st.checkbox(
                "Incluir na assinatura de contratos e recibos",
                value=False,
                key="novo_contato_assina_docs"
            )


            st.write('')
            # Botão de salvar
            if st.button(
                "Salvar contato",
                type="primary",
                icon=":material/save:",
                key="salvar_novo_contato"
            ):

                # Validação de campos
                if not nome.strip() or not funcao.strip():
                    st.warning("Nome e função são obrigatórios.")
                    return

                # Validação de e-mail
                if email and not email_valido(email):
                    st.warning("Digite um e-mail válido.")
                    return

                # Estrutura do contato
                contato = {
                    "nome": nome.strip(),
                    "funcao": funcao.strip(),
                    "telefone": telefone.strip(),
                    "email": email.strip(),
                    "assina_docs": assina_docs,  # 👈 NOVO
                    "autor": st.session_state.nome,
                }

                # Insere o contato no projeto
                resultado = col_projetos.update_one(
                    {"_id": st.session_state.projeto_atual},
                    {"$push": {"contatos": contato}}
                )




                if resultado.modified_count == 1:

                    # ###############################################################
                    # Tenta aplicar permissão de leitura na pasta do projeto
                    # ###############################################################

                    servico_drive = obter_servico_drive()

                    # Obtém (ou cria) a pasta do projeto

                    # Recupera a sigla diretamente do dataframe do projeto
                    sigla = df_projeto["sigla"].values[0]

                    pasta_id = obter_pasta_projeto(
                        servico_drive,
                        id_projeto_atual,
                        df_projeto["codigo"].values[0],
                        sigla,
                        col_projetos
                    )


                    # Aplica permissão apenas para o contato recém-criado
                    add_permissao_drive(servico_drive, pasta_id, contato)



                    st.success("Contato cadastrado com sucesso!", icon=":material/check:")
                    time.sleep(3)
                    st.rerun()



                else:
                    st.error("Erro ao salvar contato.")





        # ========================================================
        # EDITAR CONTATO
        # ========================================================
        with editar_tab:

            # Recupera os contatos do projeto
            contatos_local = (
                df_projeto["contatos"].values[0]
                if "contatos" in df_projeto.columns
                else []
            )

            # Se for tipo_usuario beneficiário, ele só pode editar os que ele cadastrou.

            if st.session_state.get("tipo_usuario") == "beneficiario":
                contatos_usuario = [
                    c for c in contatos_local
                    if c.get("autor") == st.session_state.nome
                ]
            else:
                # Outros usuários veem todos
                contatos_usuario = contatos_local



            if not contatos_usuario:

                st.write("Não há contatos cadastrados por você.")

            else:

                # Mapa amigável para seleção
                mapa_contatos = {
                    f"{c['nome']} — {c['funcao']}": c
                    for c in contatos_usuario
                }


                # =============================================================================
                # SELECTBOX COM VALOR VAZIO
                # =============================================================================

                opcoes_contatos = [""] + list(mapa_contatos.keys())

                contato_label = st.selectbox(
                    "Selecione o contato",
                    options=opcoes_contatos,
                    index=0
                )


                # Se nada foi selecionado, apenas informa
                if not contato_label:

                    st.caption("Selecione um contato para editar.")

                else:

                    contato_selecionado = mapa_contatos[contato_label]

        


                    # Campos editáveis
                    nome = st.text_input("Nome", value=contato_selecionado["nome"])
                    funcao = st.text_input("Função no projeto", value=contato_selecionado["funcao"])
                    telefone = st.text_input("Telefone", value=contato_selecionado.get("telefone", ""))
                    email = st.text_input("E-mail", value=contato_selecionado.get("email", ""))

                    # CHECKBOX PRÉ-CARREGADO DO BANCO
                    assina_docs = st.checkbox(
                        "Incluir na assinatura de contratos e recibos",
                        value=contato_selecionado.get("assina_docs", False),
                        key=f"editar_contato_assina_docs_{contato_selecionado['nome']}"
                    )


                    st.write('')
                    # Botão de salvar alterações
                    if st.button(
                        "Salvar alterações",
                        type="primary",
                        icon=":material/save:",
                        key="salvar_editar_contato"
                    ):

                        if not nome.strip() or not funcao.strip():
                            st.warning("Nome e função são obrigatórios.")
                            return


                        filtro = {
                            "_id": st.session_state.projeto_atual,
                            "contatos.nome": contato_selecionado["nome"],
                            "contatos.funcao": contato_selecionado["funcao"],
                        }

                        # Se for beneficiário, adiciona restrição de autor
                        if st.session_state.get("tipo_usuario") == "beneficiario":
                            filtro["contatos.autor"] = st.session_state.nome


                        resultado = col_projetos.update_one(
                            filtro,
                            {
                                "$set": {
                                    "contatos.$.nome": nome.strip(),
                                    "contatos.$.funcao": funcao.strip(),
                                    "contatos.$.telefone": telefone.strip(),
                                    "contatos.$.email": email.strip(),
                                    "contatos.$.assina_docs": assina_docs,
                                }
                            }
                        )


                        if resultado.modified_count == 1:

                            # Verifica se houve alteração no e-mail
                            email_antigo = contato_selecionado.get("email", "").strip()
                            email_novo = email.strip()

                            if email_novo and email_novo != email_antigo:

                                # Inicializa serviço do Drive sob demanda
                                servico_drive = obter_servico_drive()

                                # Recupera a sigla diretamente do dataframe do projeto
                                sigla = df_projeto["sigla"].values[0]

                                # Obtém (ou cria) a pasta do projeto
                                pasta_id = obter_pasta_projeto(
                                    servico_drive,
                                    id_projeto_atual,
                                    df_projeto["codigo"].values[0],
                                    sigla,
                                    col_projetos
                                )

                                # Estrutura mínima do contato para a função
                                contato_atualizado = {
                                    "email": email_novo
                                }

                                # Aplica permissão apenas para o novo e-mail
                                add_permissao_drive(servico_drive, pasta_id, contato_atualizado)

                            st.success("Contato atualizado com sucesso!", icon=":material/check:")
                            time.sleep(3)
                            st.rerun()


                        else:
                            st.error("Erro ao atualizar contato.")





        # ========================================================
        # REMOVER CONTATO
        # ========================================================
        with remover_tab:



            # Recupera os contatos do projeto
            contatos_local = (
                df_projeto["contatos"].values[0]
                if "contatos" in df_projeto.columns
                else []
            )

            # Beneficiário só vê os próprios contatos
            if st.session_state.get("tipo_usuario") == "beneficiario":

                contatos_usuario = [
                    c for c in contatos_local
                    if c.get("autor") == st.session_state.nome
                ]

            else:

                contatos_usuario = contatos_local



            # Sem contatos
            if not contatos_usuario:

                st.write("Não há contatos cadastrados por você.")

            else:
                # =========================================================================
                # MAPA DE CONTATOS
                # =========================================================================

                mapa_contatos = {
                    f"{c['nome']} — {c['funcao']}": c
                    for c in contatos_usuario
                }

                # =========================================================================
                # SELECTBOX VAZIO
                # =========================================================================

                opcoes_contatos = [""] + list(mapa_contatos.keys())

                contato_label = st.selectbox(
                    "Selecione o contato",
                    options=opcoes_contatos,
                    index=0,
                    key="select_remover_contato"
                )

                # Nada selecionado
                if not contato_label:

                    st.caption("Selecione um contato para remover.")

                else:

                    contato_selecionado = mapa_contatos[contato_label]

                    st.write("Você tem certeza que quer remover esse contato?")
                    st.write("Essa remoção não poderá ser desfeita.")

                    # =====================================================================
                    # BOTÃO REMOVER
                    # =====================================================================

                    if st.button(
                        "Confirmar remoção",
                        type="primary",
                        icon=":material/delete:",
                        key="confirmar_remocao_contato"
                    ):

                        filtro = {
                            "_id": st.session_state.projeto_atual
                        }

                        contato_remover = {
                            "nome": contato_selecionado["nome"],
                            "funcao": contato_selecionado["funcao"]
                        }

                        # Beneficiário só remove os próprios contatos
                        if st.session_state.get("tipo_usuario") == "beneficiario":

                            contato_remover["autor"] = st.session_state.nome

                        resultado = col_projetos.update_one(
                            filtro,
                            {
                                "$pull": {
                                    "contatos": contato_remover
                                }
                            }
                        )

                        if resultado.modified_count == 1:

                            st.success(
                                "Contato removido com sucesso.",
                                icon=":material/check:"
                            )

                            time.sleep(3)

                            st.rerun()

                        else:

                            st.error("Erro ao remover contato.")















    if "visitante" not in st.session_state.get("tipo_usuario"):

        with st.container(horizontal=True, horizontal_alignment="right"):
            if st.button(
                "Gerenciar contatos",
                icon=":material/edit:",
                type="secondary",
                width=200,
                key="gerenciar_contatos"
            ):
                gerenciar_contatos()








    contatos = (
        df_projeto["contatos"].values[0]
        if "contatos" in df_projeto.columns and df_projeto["contatos"].values[0]
        else []
    )

    if not contatos:
        st.caption("Não há contatos cadastrados.")
    else:
        df_contatos = pd.DataFrame(contatos)

        # Coluna de exibição: assina documentos
        df_contatos["Assina documentos"] = df_contatos.apply(
            lambda row: "Sim" if row.get("assina_docs", False) is True else "",
            axis=1
        )

        # Renomeia colunas para exibição
        df_contatos = df_contatos.rename(columns={
            "nome": "Nome",
            "funcao": "Função no projeto",
            "telefone": "Telefone",
            "email": "E-mail"
        })

        # Define ordem das colunas
        df_contatos = df_contatos[
            ["Nome", "Função no projeto", "Telefone", "E-mail", "Assina documentos"]
        ]

        with st.container():
            ui.table(data=df_contatos, key="tabela_contatos")



# ==========================================================
# MODO DE EDIÇÃO
# ==========================================================

else:

    st.subheader("Editar")

    aba_info, aba_direcoes_publico, aba_contratos = st.tabs([
        "Informações cadastrais",
        "Direções estratégicas e Público",
        "Contrato e Aditivos"
    ])

    with aba_info:

        # lista de ids das organizações (usada no selectbox)
        lista_org_ids = list(mapa_org_id_nome.keys())

        with st.form("form_editar_projeto", border=False):

            col1, col2, col3 = st.columns(3)

            # ---------- EDITAL ----------
            lista_editais = df_editais["codigo_edital"].tolist()

            # Garante que o valor atual exista na lista
            edital_atual = projeto.get("edital")
            if edital_atual in lista_editais:
                index_edital = lista_editais.index(edital_atual)
            else:
                index_edital = 0  

            edital = col1.selectbox(    # Coluna 1
                "Edital *",
                options=lista_editais,
                index=index_edital
            )
            
            # ---------- CÓDIGO ----------
            codigo = col2.text_input("Código do Projeto *", projeto["codigo"])      # Coluna 2    

            # ---------- SIGLA ----------
            sigla = col3.text_input("Sigla do Projeto *", projeto["sigla"])      # Coluna 3



            # ---------- ORGANIZAÇÃO ----------
            ###########################################################################################################
            # SELECTBOX ORGANIZAÇÃO
            # mostra nome da organização, mas retorna o _id
            ###########################################################################################################

            # id atual armazenado no projeto
            id_organizacao_atual = projeto.get("id_organizacao")

            # define o index correto
            if id_organizacao_atual in lista_org_ids:
                index_organizacao = lista_org_ids.index(id_organizacao_atual)
            else:
                index_organizacao = 0

            id_organizacao = st.selectbox(
                "Organização *",
                options=lista_org_ids,
                index=index_organizacao,
                format_func=lambda x: mapa_org_id_nome[x]  # exibe nome da organização
            )



            # ---------- NOME DO PROJETO ----------
            nome = st.text_input("Nome do Projeto *", projeto["nome_do_projeto"])

            # ---------- OBJETIVO GERAL ----------
            objetivo = st.text_area(
                "Objetivo geral *",
                projeto.get("objetivo_geral", "")
            )

            col1, col2, col3 = st.columns(3)

            # ---------- DURAÇÃO ----------

            duracao = col1.number_input(
                "Duração (meses) *",
                min_value=1,
                value=int(projeto["duracao"])
            )


            with col2:

                # ---------- DATA DE INÍCIO DO CONTRATO ----------
                
                data_inicio_dt = pd.to_datetime(
                    projeto["data_inicio_contrato"],
                    dayfirst=True
                ).date()


                data_inicio = date_picker(
                    label="Data de início do contrato",
                    value=data_inicio_dt,

                    # value=pd.to_datetime(projeto["data_inicio_contrato"], dayfirst=True),
                    format="dd/MM/yyyy",
                    locale="pt_BR",
                    one_tap=True,
                    key="data_inicio_contrato"
                )


            with col3:

                # ---------- DATA DE FIM DO CONTRATO ----------

                data_fim_dt = pd.to_datetime(
                    projeto["data_fim_contrato"],
                    dayfirst=True
                ).date()

                data_fim = date_picker(
                    label="Data de fim do contrato",
                    value=data_fim_dt,
                    format="dd/MM/yyyy",
                    locale="pt_BR",
                    one_tap=True,
                    key="data_fim_contrato"
                )




            # ---------- RESPONSÁVEL(IS) (VINCULADO ÀS PESSOAS) ----------

            id_projeto = str(projeto["_id"])

            # Filtra apenas beneficiários
            df_pessoas_benef = df_pessoas[
                df_pessoas["tipo_usuario"] == "beneficiario"
            ].copy()

            lista_beneficiarios = df_pessoas_benef["nome_completo"].dropna().tolist()

            # Responsáveis atuais = pessoas que já têm o projeto no array
            responsaveis_atuais = df_pessoas_benef[
                df_pessoas_benef["projetos_ids"].apply(
                    lambda x: isinstance(x, list) and
                    id_projeto in [str(item) for item in x]
                )
            ]["nome_completo"].tolist()

            responsavel = st.multiselect(
                "Responsável",
                options=lista_beneficiarios,
                default=responsaveis_atuais
            )



            # ---------- PADRINHO / MADRINHA ----------

            # Lista de opções
            opcoes_padrinho_madrinha = sorted(df_pessoas_internos["nome_completo"].tolist())

            # Pessoas atualmente associadas a este projeto
            id_projeto = str(projeto["_id"])

            padrinhos_atuais = df_pessoas_internos[
                df_pessoas_internos["projetos_ids"].apply(
                    lambda x: isinstance(x, list) and
                    id_projeto in [str(item) for item in x]
                )
            ]["nome_completo"].tolist()

            padrinho_madrinha = st.multiselect(
                "Padrinho / Madrinha",
                options=opcoes_padrinho_madrinha,
                default=padrinhos_atuais
            )







            st.divider()

            # ---------- TOGGLE DE CANCELADO ----------

            # st.write('')
            # st.write('')

            # STATUS ATUAL DO PROJETO
            status_atual = projeto.get("status")  # pode ser None
            projeto_cancelado_atual = status_atual == "Cancelado"

            projeto_cancelado = st.toggle(
                "Projeto cancelado",
                value=projeto_cancelado_atual
            )

            # Define o novo status
            if projeto_cancelado:
                novo_status = "Cancelado"
            else:
                novo_status = None



            st.write("")

            salvar = st.form_submit_button("Salvar alterações", key="salvar_alteracoes_cadastrais", icon=":material/save:", type="primary", width=250)

            # ---------- SALVAR ----------
            if salvar:

                # --------------------------------------------------
                # VALIDAÇÕES ANTES DE SALVAR
                # --------------------------------------------------

                campos_obrigatorios = {
                    "Edital": edital,
                    "Código do Projeto": codigo,
                    "Sigla do Projeto": sigla,
                    "Organização": id_organizacao,
                    "Nome do Projeto": nome,
                    "Objetivo Geral": objetivo,
                    "Duração do Projeto": duracao,
                }

                # Verifica campos vazios
                campos_faltando = [
                    nome for nome, valor in campos_obrigatorios.items()
                    if not valor
                ]

                if campos_faltando:
                    st.error(
                        f":material/warning: Preencha os campos obrigatórios: {', '.join(campos_faltando)}"
                    )

                else:
                    # --------------------------------------------------
                    # VALIDAÇÃO DE UNICIDADE (ignorando o próprio projeto)
                    # --------------------------------------------------

                    projeto_id = projeto["_id"]

                    sigla_existente = col_projetos.find_one({
                        "sigla": sigla,
                        "_id": {"$ne": projeto_id}
                    })

                    codigo_existente = col_projetos.find_one({
                        "codigo": codigo,
                        "_id": {"$ne": projeto_id}
                    })

                    if sigla_existente:
                        st.warning(f":material/warning: A sigla **{sigla}** já está cadastrada em outro projeto.")
                    
                    elif codigo_existente:
                        st.warning(f":material/warning: O código **{codigo}** já está cadastrado em outro projeto.")

                    else:
                        with st.spinner("Salvando alterações..."):

                            # --------------------------------------------------
                            # ATUALIZAÇÃO DO NOME DA PASTA NO GOOGLE DRIVE
                            # --------------------------------------------------

                            codigo_anterior = projeto.get("codigo", "")
                            sigla_anterior = projeto.get("sigla", "")

                            # Verifica se houve alteração no código ou na sigla.
                            if (
                                codigo != codigo_anterior
                                or sigla != sigla_anterior
                            ):

                                try:

                                    # Conecta ao Google Drive somente quando necessário.
                                    servico_drive = obter_servico_drive()

                                    # Renomeia a pasta existente, preservando seu conteúdo.
                                    renomear_pasta_projeto(
                                        servico=servico_drive,
                                        id_projeto=projeto_id,
                                        codigo_anterior=codigo_anterior,
                                        sigla_anterior=sigla_anterior,
                                        novo_codigo=codigo,
                                        nova_sigla=sigla,
                                        col_projetos=col_projetos
                                    )

                                except Exception:
                                    st.error(
                                        "Não foi possível atualizar o nome da pasta "
                                        "do projeto no Google Drive. "
                                        "As alterações cadastrais não foram salvas."
                                    )
                                    st.stop()

                            # --------------------------------------------------
                            # ATUALIZAÇÕES NA COLEÇÃO DE PROJETOS
                            # --------------------------------------------------

                            col_projetos.update_one(
                                {"_id": projeto_id},
                                {
                                    "$set": {
                                        "edital": edital,
                                        "codigo": codigo,
                                        "sigla": sigla,
                                        "id_organizacao": id_organizacao,
                                        "nome_do_projeto": nome,
                                        "objetivo_geral": objetivo,
                                        "duracao": duracao,
                                        "data_inicio_contrato": data_inicio.strftime("%d/%m/%Y"),
                                        "data_fim_contrato": data_fim.strftime("%d/%m/%Y"),
                                    }
                                }
                            )



                            # Atualiza status separadamente
                            if novo_status:
                                col_projetos.update_one(
                                    {"_id": projeto_id},
                                    {"$set": {"status": novo_status}}
                                )
                            else:
                                # Remove o campo se existir
                                col_projetos.update_one(
                                    {"_id": projeto_id},
                                    {"$unset": {"status": ""}}
                                )

                            # Atualizações na coleção de Pessoas
                            # ATUALIZA PADRINHOS DO PROJETO

                            # Pessoas que eram padrinhos antes
                            padrinhos_antes = set(padrinhos_atuais)

                            # Pessoas selecionadas agora
                            padrinhos_novos = set(padrinho_madrinha)

                            # Pessoas que precisam ser removidas
                            remover = padrinhos_antes - padrinhos_novos

                            # Pessoas que precisam ser adicionadas
                            adicionar = padrinhos_novos - padrinhos_antes

                            # Remove projeto das pessoas removidas
                            for nome in remover:
                                col_pessoas.update_one(
                                    {"nome_completo": nome},
                                    {"$pull": {"projetos_ids": projeto_id}}
                                )

                            # Adiciona projeto às pessoas novas
                            for nome in adicionar:
                                col_pessoas.update_one(
                                    {"nome_completo": nome},
                                    {"$addToSet": {"projetos_ids": projeto_id}}
                                )


                            # --------------------------------------------------
                            # ATUALIZA RESPONSÁVEIS DO PROJETO (NAS PESSOAS)
                            # --------------------------------------------------

                            # Pessoas que eram responsáveis antes
                            responsaveis_antes = set(responsaveis_atuais)

                            # Pessoas selecionadas agora
                            responsaveis_novos = set(responsavel)

                            # Pessoas que precisam ser removidas
                            remover = responsaveis_antes - responsaveis_novos

                            # Pessoas que precisam ser adicionadas
                            adicionar = responsaveis_novos - responsaveis_antes

                            # Remove projeto das pessoas que saíram
                            for nome in remover:
                                col_pessoas.update_one(
                                    {"nome_completo": nome},
                                    {"$pull": {"projetos_ids": projeto_id}}
                                )

                            # Adiciona projeto às pessoas novas
                            for nome in adicionar:
                                col_pessoas.update_one(
                                    {"nome_completo": nome},
                                    {"$addToSet": {"projetos_ids": projeto_id}}
                                )

                        st.success("Projeto atualizado com sucesso!", icon=":material/check:")
                        time.sleep(3)
                        st.rerun()








    with aba_direcoes_publico:

        col1, col2 = st.columns(2, gap="large")

        # ======================================================
        # COLUNA 1 — DIREÇÕES ESTRATÉGICAS
        # ======================================================




        with col1:

            st.write('')

            st.markdown("##### Direções estratégicas")
    
            st.write('')

            # --------------------------------------------------
            # BUSCA DIREÇÕES DO EDITAL
            # --------------------------------------------------

            edital_nome = projeto.get("edital")
            edital = col_editais.find_one({"codigo_edital": edital_nome})

            direcoes_edital = edital.get("direcoes_estrategicas", []) if edital else []

            direcoes_salvas = projeto.get("direcoes_estrategicas", [])

            if not isinstance(direcoes_salvas, list):
                direcoes_salvas = []

            estrutura_final = []

            # --------------------------------------------------
            # LOOP DIREÇÕES
            # --------------------------------------------------

            for direcao in sorted(direcoes_edital, key=lambda x: x.get("tema", "")):

                tema = direcao.get("tema")
                if not tema:
                    continue

                ja_marcada = any(
                    isinstance(d, dict) and d.get("tema") == tema
                    for d in direcoes_salvas
                )

                marcar_direcao = st.checkbox(
                    tema,
                    value=ja_marcada,
                    key=f"direcao_{tema}"
                )

                sub_selecionadas = []

                # --------------------------------------------------
                # SE MARCAR → RENDERIZA IMEDIATAMENTE
                # --------------------------------------------------

                if marcar_direcao:

                    subcategorias = direcao.get("subcategorias", [])

                    sub_salvas = next(
                        (
                            d.get("subcategorias", [])
                            for d in direcoes_salvas
                            if isinstance(d, dict) and d.get("tema") == tema
                        ),
                        []
                    )

                    for sub in sorted(subcategorias, key=lambda x: x.get("nome_subcategoria", "")):

                        margem_esq, bloco = st.columns([1, 10])

                        nome_sub = sub.get("nome_subcategoria")
                        if not nome_sub:
                            continue

                        marcar_sub = bloco.checkbox(
                            nome_sub,
                            value=nome_sub in sub_salvas,
                            key=f"sub_{tema}_{nome_sub}"
                        )

                        if marcar_sub:
                            sub_selecionadas.append(nome_sub)

                    estrutura_final.append({
                        "tema": tema,
                        "subcategorias": sub_selecionadas
                    })

            # --------------------------------------------------
            # BOTÃO SALVAR (FORA DE FORM)
            # --------------------------------------------------

            st.write('')

            if st.button(
                "Salvar direções estratégicas",
                icon=":material/save:",
                type="primary",
                key="btn_salvar_direcoes"
            ):

                col_projetos.update_one(
                    {"_id": projeto["_id"]},
                    {
                        "$set": {
                            "direcoes_estrategicas": estrutura_final
                        }
                    }
                )

                st.success("Direções estratégicas atualizadas com sucesso!", icon=":material/check:")
                time.sleep(3)
                st.rerun()






        # ======================================================
        # COLUNA 2 — PÚBLICOS
        # ======================================================


        with col2:

            st.write('')
            st.markdown("##### Públicos")
            st.write('')

            with st.form("form_publicos", border=False):

                opcoes_publicos = df_publicos["publico"].dropna().tolist()

                publicos_atual = projeto.get("publicos", [])

                if not isinstance(publicos_atual, list):
                    publicos_atual = []

                publicos = []

                for publico in opcoes_publicos:
                    checked = st.checkbox(
                        publico,
                        value=publico in publicos_atual
                    )
                    if checked:
                        publicos.append(publico)

                st.write('')

                salvar_publicos = st.form_submit_button(
                    "Salvar públicos",
                    icon=":material/save:",
                    type="primary",
                    width="content"
                )

                if salvar_publicos:

                    col_projetos.update_one(
                        {"_id": projeto["_id"]},
                        {
                            "$set": {
                                "publicos": publicos
                            }
                        }
                    )

                    st.success("Públicos atualizados com sucesso!", icon=":material/check:")
                    time.sleep(3)
                    st.rerun()





    with aba_contratos:

        # =========================================================================
        # DADOS DO CONTRATO
        # =========================================================================

        st.markdown("##### Dados do contrato")

        # -------------------------------------------------------------------------
        # Formulário dos dados do contrato
        # -------------------------------------------------------------------------

        with st.form("form_dados_contrato", border=False):

            with st.container(horizontal=True):

                # =========================================================================
                # DATA DE ASSINATURA
                # =========================================================================

                data_assinatura_salva = projeto.get("contrato_data_assinatura")

                if data_assinatura_salva:

                    data_assinatura_default = pd.to_datetime(
                        data_assinatura_salva
                    ).date()

                else:

                    data_assinatura_default = None

                data_assinatura_contrato = st.date_input(
                    "Data de assinatura do contrato",
                    value=data_assinatura_default,
                    format="DD/MM/YYYY",
                    width=250
                )

                # =========================================================================
                # NOME/NÚMERO DO CONTRATO
                # =========================================================================

                contrato_nome = st.text_input(
                    "Nome/Número do contrato",
                    value=projeto.get("contrato_nome", ""),
                    placeholder="Ex: IEB/CEPF/33-2026",
                    width=400
                )

            # =========================================================================
            # BOTÃO SALVAR DADOS DO CONTRATO
            # =========================================================================

            salvar_dados_contrato = st.form_submit_button(
                "Salvar dados do contrato",
                icon=":material/save:",
                type="primary"
            )

            # =========================================================================
            # SALVAR DADOS DO CONTRATO
            # =========================================================================

            if salvar_dados_contrato:

                with st.spinner("Salvando alterações..."):

                    # -----------------------------------------------------------------
                    # Converte data
                    # -----------------------------------------------------------------

                    if data_assinatura_contrato:

                        data_assinatura_dt = datetime.datetime.combine(
                            data_assinatura_contrato,
                            datetime.datetime.min.time()
                        )

                    else:

                        data_assinatura_dt = None

                    # -----------------------------------------------------------------
                    # Atualiza dados do contrato
                    # -----------------------------------------------------------------

                    col_projetos.update_one(
                        {"_id": projeto["_id"]},
                        {
                            "$set": {
                                "contrato_data_assinatura": data_assinatura_dt,
                                "contrato_nome": (
                                    contrato_nome.strip()
                                    if contrato_nome
                                    else None
                                )
                            }
                        }
                    )

                    st.success(
                        "Dados do contrato atualizados com sucesso!",
                        icon=":material/check:"
                    )

                    time.sleep(3)
                    st.rerun()


        st.divider()


        # =========================================================================
        # DOCUMENTOS
        # =========================================================================

        col1, col2 = st.columns(2, gap="large")


        # =========================================================================
        # COLUNA 1 — ADICIONAR DOCUMENTO
        # =========================================================================

        with col1:

            st.markdown("##### Adicionar documento")

            st.caption(
                "Cadastre aqui o Contrato, Aditivos e demais documentos contratuais."
            )

            with st.form("form_adicionar_documento", border=False):

                descricao_contrato = st.text_input(
                    "Descrição do documento *",
                    placeholder="Ex: Contrato principal, Aditivo 01..."
                )

                arquivo_contrato = st.file_uploader(
                    "Selecione o arquivo *",
                    type=["pdf", "docx", "doc", "jpg", "png", "xls", "xlsx", "csv"]
                )

                # ---------------------------------------------------------------------
                # BOTÃO SALVAR
                # ---------------------------------------------------------------------

                salvar_documento = st.form_submit_button(
                    "Adicionar documento",
                    icon=":material/upload_file:",
                    type="primary"
                )

                # ---------------------------------------------------------------------
                # SALVAR DOCUMENTO
                # ---------------------------------------------------------------------

                if salvar_documento:

                    # =============================================================
                    # VALIDAÇÃO
                    # =============================================================

                    if (
                        not descricao_contrato
                        or not descricao_contrato.strip()
                        or arquivo_contrato is None
                    ):

                        st.warning(
                            "Preencha a descrição e selecione um arquivo antes de salvar.",
                            icon=":material/warning:"
                        )

                    else:

                        with st.spinner("Salvando documento..."):

                            # =====================================================
                            # CONECTA AO GOOGLE DRIVE
                            # =====================================================

                            servico = obter_servico_drive()

                            # =====================================================
                            # PASTA DO PROJETO
                            # =====================================================

                            pasta_projeto = obter_pasta_projeto(
                                servico,
                                id_projeto_atual,
                                projeto["codigo"],
                                projeto["sigla"],
                                col_projetos
                            )

                            # =====================================================
                            # PASTA CONTRATOS
                            # =====================================================

                            pasta_contratos = obter_ou_criar_pasta(
                                servico,
                                "Contratos",
                                pasta_projeto
                            )

                            # =====================================================
                            # ENVIA ARQUIVO
                            # =====================================================

                            id_arquivo = enviar_arquivo_drive(
                                servico,
                                pasta_contratos,
                                arquivo_contrato
                            )

                            # =====================================================
                            # GERA LINK
                            # =====================================================

                            url_contrato = gerar_link_drive(id_arquivo)

                            # =====================================================
                            # SALVA NO MONGO
                            # =====================================================

                            col_projetos.update_one(
                                {"_id": projeto["_id"]},
                                {
                                    "$push": {
                                        "contratos": {
                                            "descricao_contrato": (
                                                descricao_contrato.strip()
                                            ),
                                            "url_contrato": url_contrato
                                        }
                                    }
                                }
                            )

                            # =====================================================
                            # SUCESSO
                            # =====================================================

                            st.success(
                                "Documento adicionado com sucesso!",
                                icon=":material/check:"
                            )

                            time.sleep(3)
                            st.rerun()





        # =========================================================================
        # COLUNA 2 — DOCUMENTOS CADASTRADOS
        # =========================================================================


        # CONTROLE DA EXCLUSÃO DE DOCUMENTOS

        if "documento_para_excluir" not in st.session_state:
            st.session_state.documento_para_excluir = None


        # DIÁLOGO DE CONFIRMAÇÃO DE EXCLUSÃO
        @st.dialog("Confirmar exclusão")
        def confirmar_exclusao_documento(documento):

            nome_documento = documento["descricao_contrato"]

            st.write(
                f"Você tem certeza que deseja excluir o documento?"
            )

            st.write(
                f"**{nome_documento}**"
            )

            # ---------------------------------------------------------------------
            # CONFIRMAR EXCLUSÃO
            # ---------------------------------------------------------------------

            if st.button(
                "Sim, excluir",
                type="primary",
                icon=":material/delete:",
            ):

                col_projetos.update_one(
                    {"_id": projeto["_id"]},
                    {
                        "$pull": {
                            "contratos": documento
                        }
                    }
                )

                # Limpa o estado antes de recarregar
                st.session_state.documento_para_excluir = None

                st.success(
                    "Documento excluído com sucesso",
                    icon=":material/check:"
                )

                time.sleep(3)

                st.rerun()



        # Coluna 2

        with col2:

            st.markdown("##### Documentos cadastrados")

            contratos = projeto.get("contratos", [])

            if contratos:

                for c in contratos:

                    nome_documento = c["descricao_contrato"]

                    # Identificador estável do documento
                    id_documento = c["url_contrato"]

                    with st.container(
                        horizontal=True,
                        vertical_alignment="center"
                    ):

                        # -----------------------------------------------------------------
                        # LINK DO DOCUMENTO
                        # -----------------------------------------------------------------

                        st.markdown(
                            f"[**{nome_documento}**]({c['url_contrato']})"
                        )

                        # -----------------------------------------------------------------
                        # BOTÃO EXCLUIR
                        # -----------------------------------------------------------------

                        if st.button(
                            "",
                            icon=":material/delete:",
                            type="tertiary",
                            help="Excluir documento",
                            key=f"selecionar_exclusao_{id_documento}"
                        ):

                            # Guarda apenas o identificador do documento
                            st.session_state.documento_para_excluir = id_documento

                            # Abre o diálogo
                            confirmar_exclusao_documento(c)


            else:

                st.markdown(
                    "<span style='color:#c46a00; font-style:italic;'>"
                    "Nenhum documento cadastrado"
                    "</span>",
                    unsafe_allow_html=True
                )



